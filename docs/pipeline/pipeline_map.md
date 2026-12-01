# The pipeline, as the code has it

State of the code: **22 October 2026, commit `1641969`**. Mapped by reading the
code (`agents/`, `definitions/agents/`, `webapp/`, `desktop/`, `tools/`), not the
older docs. To bring it up to date, see `README.md` in this folder.

Who does what, in the colours the pages use: **person**, **agent** (a model
call), **code** (deterministic), **engine** (STACK-API), **GitHub**.

**Several pipelines since 2026-11-02** (`agents/pipelines.py`,
`definitions/pipelines/`): this map is ours, `standard`, the default. Another
pipeline changes only how a question is built from its locked plan (section
C2, Small steps); Request, Plan, Review and Decision are the same.

`agents/planned_authoring.py` runs the whole flow and is the only module that
writes to git or GitHub. The exceptions are the Concierge's admin tools, the
Rules code, the reports and the quizzes (`agents/quiz.py`, since 2026-10-22).

## A · Request: the Concierge

- **Job.** It is where every sitting starts, and the person comes back to it after each question. It answers questions about the banks, writes issues, reserves the branches that will close them, and hands one branch to the Planner. It never designs or judges question content.
- **Where it lives.**
  - `agents/concierge.py` and `concierge_session.run_concierge_session`.
  - Its parts: `definitions/agents/concierge/` (1_job, 2_talk, 3_remembering_and_reporting).
  - When a question ends, it is called again with the same history plus a report (`RETURN_REPORT_TEMPLATE` / `SESSION_OUTCOME_CONTEXT_TEMPLATE`).
- **Tools** (`build_concierge_tools`). Every bank-scoped tool takes the bank as an enum of the configured names.
  - **Look:** `survey_bank`, `read_question_description`, `read_question_file`, `read_question_metadata`, `view_issue` (with the comments, since 2026-10-23), `list_repo_files`, `read_repo_file`, `read_material`, `search_materials`.
  - **Show:** `preview_question` (opens the preview for the person, the bank's version or an open branch's, and the question's page in the web app; tells the agent nothing), `show_page` (moves the person's screen to any page of the web app, a quiz or the quiz editor included (the quiz by its name or file name, through `resolve_quiz_stem`), or back/forward; `agents/show_page_tool.py`, followed by `webapp/web/src/shell/agentNavigation.ts`), `export_to_moodle`.
  - **The app's documentation:** `read_app_docs` (since 2026-11-04, issue #47; `agents/app_docs.py`): `menu`, a page by path, or `words` to search; the same files as the help site, read on demand, pictures as their alt text, links as paths it takes (another page's `app/...`, a STACK page's `stack-docs/...`). The Planner and the orchestrator have it too.
  - **Settings:** `switch_assistant` (since 2026-10-23, also the orchestrator's; `agents/assistant_switch.py`): a switchable assistant on or off at the person's request, in this sitting from its next step and, in the desktop app, in `assistants.json`, as its box on the web app's Pipeline page does.
  - **Work:** `create_or_use_issue`, `edit_issue`, `start_new_question` (since 2026-11-01: one new question with no issue, a `NEW` decision with the person's `request`; its draft made by the Planner's first step), `start_work_on_question`, `hand_to_orchestrator` (a request with several questions, since 2026-10-22: see A2; since 2026-10-23 a `create_or_use_issue` declaring several drafts while the orchestrator can take the request files the issue alone and says to hand it over, since the batch makes its own drafts; refused, with the reason, when the orchestrator is switched off or there is no web app to run the Planners), `finish_session`.
  - **Admin**, only on an explicit request, committed straight to main: `write_repo_file`, `delete_repo_file`, `create_repo_branch`, `delete_repo_branch`, `merge_branch_to_main` (each question the branch changes checked first, as Add to bank checks it, unless `add_anyway`; see the own tests below).
  - **Moving and deleting questions** (issue #31), as the bank page's Move and Delete (`agents/bank_admin.py`): `check_bank_change` (read-only: what would change, what is refused and why), then, on an explicit request and the person's yes, `apply_bank_change` (one PR, merged at once). Its `bank_changed` record is a line in the chat, and the app reads the bank again (`shell/agentNavigation.ts`).
  - **Rules and reports:** `remember_rule`, `read_rules`, `edit_instructions`, `report_problem`.
  - **Quizzes** (`agents/quiz.py`, since 2026-10-22; `_quiz_tool`): `list_quizzes`, `read_quiz` (the open draft's version if any, plus the quiz in the shape `save_quiz` takes), `save_quiz` (make one, or change one by passing `quiz`: the whole quiz each time; checked by `quiz_problems`, then its two files are committed on the quiz's draft branch `quiz-edit/<stem>` (plus a short hash of the stem when the stem isn't plain, so each quiz has its own; a branch holding another quiz is refused) and a PR is opened, or added to; only when the person asked, says its description), `export_quiz` (the questions as one import-safe XML and the steps to build the quiz by hand, into `moodle_exports/`; the version on main, else the draft's). The three that take `quiz` accept its stem, a file name or path, or its name (`resolve_quiz_stem`, since 2026-10-30). See `system_map.md`, "Quizzes".
- **Creating an issue** (`_execute_issue_action`):
  - files the issue or reuses one; the person's attachments go into its body or a comment;
  - for each question named, `reserve_branch_for_issue`: a stub for a new question, a reserved branch for an edit;
  - **a new question's path is reserved** (`question_bank.reserved_new_question_path`, since 2026-10-22): under a per-bank lock (a thread lock plus a lock file in the clone's `.git`), held until the stub is pushed and its PR open, the path is checked against main and every draft in progress (a `question-edit/` branch with an open PR, or younger than 30 minutes); a taken name gets `_2`, `_3`, … and the chat says so (`path_renamed`). `run_one_question_pipeline`'s NEW start does the same, and so does a question made by hand in the blank form (`app_service.commit_hand_edit`, around its branch and first commit). The lock file holds the holder's process id and a token: a file whose process is gone is broken at once (else after 10 minutes), only our own token is removed, and every git/gh call made under the lock times out after 120 s. A path already on main is still refused;
  - opens the PR at once with `push_and_open_pr` ("New question: …" / "Edit: …"). Its body ends "Closes #N." when there is a single branch, otherwise "Part of #N.".
- **Handoff.** A `ParsedConciergeDecision`: mode, bank_name, relative_path, resume_branch, user_language, request (start_new_question's words of the person, added to the Planner's opening message as `USER_REQUEST_NOTE` since 2026-11-09).
  - A branch that isn't on origin is refused, and the real branch is named.
  - The issue text is not in the handoff; the Planner fetches it.
- **"Nothing unless asked"** is held in three places: the prompt, the web app's New question (which files no issue), and Issues (`bank_requests.py`, button-driven).
- **Other ways in:** New question (`new_question.py`, straight to the Planner; with `change_path`, Change with the AI on a question already in the bank), Issues → Start working (`bank_requests.start_working`), Carry on with the AI on a draft (`POST /drafts/continue`, the same helper as an issue's Plan with the AI; since 2026-10-30), and the navigation row (`navigation_request.py`). In the navigation row a pick only previews; only the Concierge↔Planner switch travels as a request.

## A2 · A batch: the orchestrator (since 2026-10-22, session 5; optional)

For a request (an issue) with more than one question, and, since the one road (2026-11-01, issue #46, `docs/one_road.md`), for every question. **The agent talks, the code runs** (standing principle #2: `agents/batch.py` is the orchestration, in its own module).
- **The hand-over.** The Concierge's `hand_to_orchestrator(bank, issue, user_language)` ends its stretch (`ConciergeTurnOutcome.batch`); the router in `run_planned_pipeline` calls `orchestrator.hand_over`: the batch is made from the request (or the one already going is taken), the person's screen goes to the batch's page (`show_page` "batch"), and the talk runs in the same sitting, journalled under the batch's orchestrator run. When it ends (`back_to_concierge`) the Concierge is told (`HANDED_BACK_NOTE`). From the batch's page, "Talk to the orchestrator" starts a sitting of its own (`orchestrator_pipeline`: a fixed greeting, no billed opening).
- **The orchestrator** (`agents/orchestrator.py`; parts `definitions/agents/orchestrator/` 1_job, 2_how_this_app_works, drafts of 2026-10-22; Sonnet 5.5, low; can be switched off). Tools: `read_batch` (the status, from the code), `set_questions` (the list it proposes, with `follows` as positions in the list, before the start; writes nothing; a sub-issue number must be an open sub-issue of the request, never the request itself, and a question without one takes the open sub-issue of its title), `start_batch` (on the person's yes: the missing sub-issues; the scheduler's thread then makes the drafts and starts the Planners, so the turn never waits for GitHub), `save_batch_plan` (since 2026-11-26, in place of `save_brief`: the batch plan, into the batch's file and the request's text between `PLAN_START`/`PLAN_END`, replacing an older brief; one version more each save; the person approves it as the version shown, and `start` waits for that when there is one), `read_batch_plan`, `set_sources` (the materials the batch works from), `send_changes` (a change to one Planner's plan, sent by itself, marked as its own; kept for the person instead when the person is talking to that Planner, switched the changes off, or it already sent `AUTO_CHANGES_PER_QUESTION` = 2), `message_planner`, `read_planner` (a summary: stage, latest plan, last message; `whole` adds its whole conversation), `read_reviews` (the cross-check's material, below), the four quiz tools on the batch's bank (only when the person asks), `read_material`, `search_materials` and `read_issue` (since 2026-10-23), `abandon_batch` (since 2026-10-23: every Planner stops now; once each has stopped, the scheduler closes its draft's PR and deletes its branch, and closes its sub-issue and the request as not planned, each only as the person asked; `batch.abandon`), `switch_assistant` (below), `show_page` (since 2026-10-28: the screen moved when the person asks, as the Concierge and the Planner have it), `read_app_docs` (since 2026-11-04), `back_to_concierge`. No tool approves a plan. Its opening (`opening`) has the request's text and comments, and the materials' names. What the person attaches in its chat becomes a comment on the request before the turn (`post_attachments`, only what the request doesn't carry yet), and the orchestrator is told so (`ATTACHMENTS_POSTED_NOTE`): a Planner already working read its request when it started.
- **The one road** (`agents/work.py`, since 2026-11-01): every question's Planner starts through `start_question` (New question, Change with the AI, an issue's Start working on this with the AI, Carry on with the AI; the batch's own scheduler through the same `PlannerHost.start_planner(PlannerStart)`). It finds the item holding the question (by its draft, else a running batch by its sub-issue): its Planner working, or a batch not at it yet, is refused in words (`AlreadyWorking`, 409; an issue's `/start` asks first with `work.check`, so no second draft is made, #44); its Planner ended, it starts again in the same item. Else an item of one (`single`): the scheduler follows it (its draft, locked plan, review, outcome) with no orchestrator, trial, cap, cross-check or request closing, and Build it stays in its conversation. A batch reaching a sub-issue whose draft an item of one works on takes that conversation over (`_take_over_single`). Items of one are left out of the batch list and `for_issue`. The Concierge's hand-over (A) goes the same way in the app: `run_planned_pipeline` asks `work.question_starter()` (set per Guide sitting by `conversations.guide_starter`), the Planner starts in a sitting of its own in the same conversation (its first message the app's, shown as "The Guide handed the question to the Planner."), and the Guide's sitting ends; refused, the Guide is told why (`HAND_OVER_REFUSED`). The dev UI and the command line, with no starter, keep the Planner in the Guide's sitting. Across computers, the draft's pull request carries a hidden mark, "an assistant is writing this draft" (`agents/draft_mark.py`: login and a time 20 minutes ahead), claimed by `work.start_question` and the batch's `_start_question` (a colleague's fresh mark: refused in words, nothing started), renewed every 10 minutes by `_keep_marks` on the scheduler's tick, removed when the Planner stops, and kept by `push_and_open_pr`'s rewrite of the text; best effort. A question stopped on an error keeps why (`ended_why`, the run host's crash words) for its row's Carry on from their version. The cross-check's findings: `suggest_changes` keeps them per question; the batch page's Send to its Planner (or Send all) sends them as the person's request (`send_suggestion`, `PlannerHost.tell_as_person`), issue #45.
- **The batch** (`agents/batch.py`), one JSON file per batch in `BATCHES_DIR` (`experiments/batches`, or the desktop data folder). Its questions are the request's open sub-issues, or the orchestrator's list, made into sub-issues by `start()` (which first takes an open sub-issue of the same title). Each question gets a draft when its Planner starts (`reserve_branch_for_issue(..., closes_on_merge=True)`: "Closes #sub"; a draft the sub-issue already has is taken instead; the batch is saved with the draft before its Planner starts, so a Planner that fails to start leaves a problem on its row and no second draft) and a Planner sitting (`PlannerHost.start_planner`, its first message from the orchestrator: the sub-issue, the batch, and the locked plan of each question it follows).
- **The scheduler** (`tick`, every 2 s on `BatchRunner`'s thread while a batch runs, and after each action but Start: Start only wakes the thread, which takes the first step, so the request returns at once; a step that fails is kept on the batch, `scheduler_problem`, and shown on its page until one goes through): records how each sitting ended; keeps each locked plan (`plan_saved` with `locked`); sends Build it for approved plans, the first one alone (`trial`) and the rest once its build reached a review that passed STACK's checks (else held until `release()`; a first build that never ran, its Build it undone or lost to a restart, is no trial, and the next approved plan builds alone instead); starts Planners up to `max_runs()` (6, `BATCH_MAX_RUNS`), a follower only once what it follows is locked; closes the request (`edit_issue`, completed) when every question is in the bank (`DONE`); with every conversation over and some not in the bank, `ENDED` and the request stays open. A question that ended crashed, kept or stopped is looked up on GitHub when the batch is read (`notice_merges`, at most once a minute; at once after the Concierge's `merge_branch_to_main` or the page's "Add to bank again"): a draft merged elsewhere counts as in the bank, and the request then closes. A crash after the person's Add to bank (`add_failed`) offers "Add to bank again" on its row (`add_again`: the draft's open PR merged as GitHub has it).
- **Status from the code** (`view`, `describe`): each question's stage (waiting, not started, planning, plan ready, approved, building, review, in the bank, kept, discarded, stopped, error, interrupted), since when (from its records), what its Planner is doing now (`doing`: the run host's `activity` line while it works, with `doing_since`; the page reads it every 2 s), what waits for the person. No cost per question and no running total, on the page or in `describe` (since 2026-10-23).
- **Approvals** (decision 9; since 2026-10-23 also the orchestrator's `press_build_it`, the same road, `approved_by` naming it in the Planner's conversation; a Planner marks an agreed plan `ready_to_build` with `save_plan_draft`, and its Build it button shows it): on the page (`approve`: ticked, or all plans ready), each for the plan the person saw (the page sends each plan's `plan_version`, its count of plan saves, and `approve` names back as changed one that differs now or wasn't sent; `approved_drafts`: a later plan save undoes it); never adding to the bank, which stays in each question's conversation. A follower of a question that ended without a locked plan, or a draft that couldn't be made, shows its reason and ends the batch's wait; Resume (Try again) retries it.
- **No spending cap** (Michele, 2026-11-01: no caps on money or tokens; automatic loops are capped instead). The euro cap of 2026-10-23, its pause, `raise_cap`, `agents/spending_guard.py` and `agents/exchange_rate.py` are gone.
- **The person's word wins:** the run host counts each sitting's commands from the person (`person_commands`); once it moves past the batch's mark, `message_planner` is refused until the person presses Hand back. A Planner started again (Resume) starts with the mark at 0.
- **A restart** loses the Planners' sittings: at start-up the server pauses every running batch (`"restart"`, `notice_batches_after_a_restart`, never a tick); Resume starts each unfinished question's Planner again on its draft.
- **The orchestrator's words** reach a Planner as a marked message only while it plans and waits; any other time (a review included) as a note.
- **The batch plan and the check of the plans** (since 2026-11-26, Michele: a plan for batches every Planner reads; coordination automated unless the person intervenes; documents as an option). Each Planner's first message carries the batch plan's shared part and its own row (`plan_parts`: rows headed `Q1`, `Q2`, ...) and the batch's documents (`SOURCES_LINE`). Once every running Planner's plan is ready and that set wasn't checked (`plans_signature`), the check is due (`plan_check_due`); `tick`'s `_coordinate` gives it as a `[PLANS]` turn in the orchestrator's open chat, else runs `orchestrator.run_plan_check` on a thread of its own (only `AUTOMATIC_TOOLS`: reading and `send_changes`/`suggest_changes`; never in a request's thread or under the batch's lock; in the CLI inside `use_runner_context`'s hub). At most `PLAN_CHECKS_PER_QUESTION` × questions checks; off per batch (`set_auto_coordinate`); what it did is kept on the batch (`coordination`) for its page. Every question's plan is still approved by the person (decision 9 stands). The tests switch the automatic checks off (`AUTOMATIC_CHECKS`, tests/conftest.py).
- **The cross-check** (since 2026-10-22, Michele's request: the orchestrator reviews the Planners' final comments against the overall plan). `tick` keeps each question's final review in the batch's file (`note_review`, from its sitting's records, once its Planner's review turn is over: what the Planner said since `review_ready`, the round, whether the build passed, the marks with the person's verdicts, the students' findings with the Planner's and the person's, and where it stands); a later round's review replaces it (a translation's review doesn't). Once every question not discarded has its final review (`reviews_signature`; discarded, ended without a review or couldn't start are left out), the cross-check is due (`cross_check_due`), and `_deliver_cross_check` gives the orchestrator ONE turn, `[REVIEWS]` (`review_material`: the request's brief, each locked plan, each final review), in its open chat when it waits for the person (`talk_opened`/`talk_session`, `PlannerHost.tell_orchestrator`; the chat shows a status line, `batch_cross_check`). Until a chat is open it waits, and the page says so. A new round on any question makes it due again once all are final again. `read_reviews` gives the same material at any time and, once all are final, counts as the check. The orchestrator reports to the person; it may message a Planner, never approves.

## B · Plan: the Planner

- **Code.** `agents/planner.py`, loops in `agents/planning_session.py` (`run_planning_session`).
- **Parts.** `definitions/agents/planner/`: 1_job, 2_teaching_choices, 3_talk, 4_STACK, 5_remembering_and_reporting, 6_reference (`{cheat_sheet_list}`), 7_review.
- **What it is given:**
  - XML, metadata and plan file from the branch;
  - the issue and its parent, with their comments, always in the prompt tail (`issue_context.fetch_issue_context_block`), then the names of the person's materials (`materials.names_line`), both read once per conversation (`planning_session._issue_and_materials`);
  - an opening message for a new question, an edit, or a resumed session: a call of its own, or, when a first message is on its way (every web app sitting: the description, the Guide's hand-over, a batch's brief; `ui_bridge.first_message_on_its_way`), put in front of that message, one call (2026-11-30);
  - since 2026-11-05 (late night), the similar questions found so far, last in the tail (below).
- **Before every turn** the code re-reads the branch and the plan file (`_resync_with_branch`, `_resync_plan`) and adds BRANCH UPDATE / PLAN UPDATE blocks.
- **The plan** is one text file per question (`X_description.md`); there is no dataclass. Its headings:
  - GOAL, STRUCTURE (non-negotiable);
  - RANDOMIZATION, ANSWER TESTS, FEEDBACK (negotiable). FEEDBACK names 1–2 likely mistakes per part as the wrong answer itself, e.g. `(n-1)^2`;
  - PRT/QTEST SUGGESTIONS;
  - REFERENCE POINTERS, ADDITIONAL LANGUAGES (optional, last).

  `split_additional_languages` and `split_reference_pointers` take the last two off before the build.
- **Tools.** `PLANNER_TOOLS` is the same list in every phase, so the cache holds; each phase refuses the other phase's tools.
  - **Always:** `read_reference_file`, `read_issue`, `read_material`, `search_materials`, `remember_rule`, `edit_instructions`, `show_page`, `read_app_docs`, `report_problem`.
  - **Planning:** `save_plan_draft`, `finalize_plan(plan, agent_settings_change, as_saved)` (`as_saved`: the last saved draft locked unretyped, since 2026-11-26), `abandon_session`, `similar_questions(words)`, `start_from(id)` (since 2026-11-26).
- **Similar questions** (`agents/similar_questions.py`, since 2026-11-05, late night): the plan library (section B2) searched with
  the English words the Planner writes, before its first draft (3_talk), and again by code on its first saved draft, with
  that draft's GOAL and STRUCTURE (what turned up new comes back with "Saved"). What was found stays in the prompt tail.
  Since 2026-11-28 the words are the request restated (`REQUEST_FIELDS`: topic, student, answer, level, also, missing;
  code searches topic+student+answer+also, the finder and readers read the labelled lines); a filled `missing` is not
  searched (`ASK_FIRST`: the Planner asks the person); plain `words` still work. The shortlist is 12. Every search,
  card shown and choice is a line of `experiments/similar_choices.jsonl` (`agents/search_choices.py`;
  `python -m agents.search_choices` prints how often a found plan was taken and the requests that found nothing);
  `tools/search_bench.py` reruns the 30-request benchmark (`experiments/search_bench/`, untracked).
  With the pipeline's `docs_reader` tool on (ours), the plans are read like the documentation (since 2026-11-26): code shortlists 6 (`SHORTLIST_PLANS`), the docs finder chooses from their index rows, a reader per plan proposes it WHOLE (with WHY and DIFFERS; at most 2 a search, `plans_corpus`) or quotes lines; the Planner reads the whole proposals first with where each is from and its ID, then the lines, then the rest by name; the finder's and readers' calls count with the planning's. Without it, code's list as before, each with its ID. **`show_similar(ids)`** (since 2026-11-26 evening, Michele: the person chooses): the Planner puts up to 3 of the plans found on the page as cards (`planner/similar_shown`: id, title, where, why, differs, plan, the question's XML for the preview); the buttons send `[[start_from:ID]]`, `[[build_as_is:ID]]` or `[[none_of_these]]` (`similar_questions.parse_choice`), done by code in the planning loop: start from it (the Planner told, `CHOSE_START_FROM`: every change, the question's too, goes in the plan), lock the found plan at once (built as it is, no Planner turn; a change to the question is then asked in the review), or none (`CHOSE_NONE`). A first draft clearly taken from a plan proposed whole (`SimilarQuestions.close_to`, 60% of its GOAL/STRUCTURE words) keeps it as its origin by code (`_planner_saves`), so the author gets that question though the Planner adapted it by hand. **`start_from(id)`** (a plan a search showed): the plan saved as the first draft, where it came from written in the log (`agents/plan_origin.py`, an entry labelled `started from`, with the plan as saved), its question shown in the preview, never committed (an XML on the branch would make the session an edit). 3_talk's three DRAFT lines: check language, decimal mark and the bank's rules before offering one as it is; `start_from` on the person's yes, saying where from; `as_saved` for an unchanged draft.
  How many: the plan block's `similar_questions` (ours: 3; 0 answers "off"). Nothing to search: the tool names what is missing
  (`not_built_text`, from `open_bank.status()`: OPEN_BANK_DIR not set, not cloned, or an index missing), and says so when only
  the person's own banks were searched (since 2026-11-26).
  - **Review:** `submit_review_decision`, `try_answer(answers, seed)`, `show_question(seed)` (`agents/review_checks.py`).
- **Person.**
  - Approval is read from meaning; typing "start" forces `finalize_plan`.
  - The plan file can be edited by hand from the first saved draft. A Planner save over an edit it hasn't seen raises `PlanChangedMeanwhile`.
- **`finalize_plan`** commits the plan labelled "plan locked" and starts the build.

## B2 · Plan in another pipeline: Small steps' Planner (since 2026-11-05; in the app since 2026-11-09)

- **The block.** A pipeline file's `"plan": {"block": ...}` (`agents/pipelines.py`'s `PLAN_BLOCKS`): `planner`, ours and the default, or `small_planner` (Small steps' file, with `format_retries`, `proposals`, `examples`). Since 2026-11-09 the app's planning session reads it: `run_planning_session` hands a NEW question with nothing planned yet (no XML on the branch, no plan saved, none locked) to `agents/small_planning_session.py`'s `run_small_planning_session` when the pipeline in use plans with `small_planner`; anything else, or a pipeline that can't be read, plans with ours. The loop: each turn's message is the Planner's in the chat (`emit("planner", "message")`; the four small agents' own records stay out of the chat), the form's plan is saved on the branch when it changed (`plan_saved`, ready to build while the whole plan is asked for a yes), Build it ("start") is `SmallPlanner.go()` with no router call, ready locks it (`PLAN_LOCKED_LABEL`, one commit) and returns it as ours does; stop abandons; a navigation request leaves; a plan edited by hand mid-conversation is kept, never saved over, and built as written. `tools/planner_bench.py` still runs it on the bench.
- **Code** (`agents/small_planner.py`) keeps the plan as a form (`agents/plan_form.py`: rows `KEY | value`, who set each field, the checks, today's plan written from it), picks the one next question (goal and parts together, then what `problems()` still names, then the whole plan; a question the build can do without, once answered, is not asked again), holds several answer boxes in a part (`PART 2 BOX x`, 2026-11-06), and searches the plan library (`agents/plan_search.py`) at the start and once the goal and parts are agreed.
- **Calls:** the plan router (the kind of message), the plan listener (the teacher's message as rows; the person's rows win and no assistant changes them), the plan drafter (a group of fields at a time, the two nearest plans as ideas; a changed goal or part redrafts the rest), the plan voice (one question, in the teacher's language). Each reply that doesn't read goes back, free, `format_retries` times.
- **The plan library** (`agents/plan_library.py`'s `load_library()`, since 2026-11-26 two sources joined): STACK's library but HELM (CC BY-NC, issues #52-#53) from the **open bank** (`agents/open_bank.py`: the clone at `OPEN_BANK_DIR` of `IDEMSInternational/STACKER-open-bank`, its committed `index/plan_library.json`, written by `tools/build_open_bank.py`, 1,248 questions, each also a folder with its import-safe XML, plan and log), and the person's native banks from a private index on their machine (`reference/plans/private_index.json` or `PRIVATE_PLAN_INDEX`, gitignored, never in the open bank; rebuilt when a bank's HEAD moved or a bank was added or removed, words carried; `tools/build_plan_library.py`). Each read into a form by code (`agents/plan_reader.py`); the words by the plan reader, once, checked for copied runs. Setup shows the open bank found or what is missing (`open_bank.status()`, the settings view's `open_bank`). Since 2026-11-26 evening STACKER copies it itself: `OPEN_BANK_URL` (IDEMS's repo by default; `off` in tests), into `<data folder>/open_bank/` (desktop) or `~/.stacker/open-bank/` (`OPEN_BANK_HOME`), one folder per address, at server start (`create_app`) or on first need (`open_bank_dir()`), updated fast-forward at most daily (`refresh()`; never over a local change, the old copy kept on a failure); `OPEN_BANK_DIR` wins and is never pulled. Settings › Banks edits the address (`PUT /api/open-bank`), Setup and Settings retry or update (`POST /api/open-bank/update`). Golden questions (`agents/golden.py`): a folder with `<name>_golden.md`; both indexes carry `golden` and `golden_why`; a golden match ranks 15% ahead (`GOLDEN_LEAD`, a multiplier); always on the Author's examples shelf, its why with it. The seed tool rewrites only folders it seeded and indexes the rest as `open:<path>`. **The community banks** (since 2026-11-28, `agents/community_banks.py`): eight checked, deduplicated community repos in gitsync's shape (`IDEMSInternational/STACKER-bank-<name>`, list in `definitions/banks/community_banks.json`, `COMMUNITY_BANKS` replaces it), copied and updated by the open bank's own `refresh()` (its `url`/`folder`/`what`) into `<copies>/community/`, or `COMMUNITY_BANK_DIRS` (never pulled); `load_library()` adds their `index/plan_library.json` after the open bank's (its own copy wins, each entry's `community` set from its source `<bank>/top/<path>.xml`), `load_catalog()` their `index/examples_catalog.json`, `library_signature()` their files' times; a plan started from one finds its question in that bank's `top/` (`plan_origin.Origin.community`, `question_file()`); the person is told "the community bank <name>" (`where_from`, `plan_search.where_text`). A bank not copied (no login while private) is left out; the open bank's `problem` is untouched. Settings › Banks shows and edits them (`/api/settings/community-banks`). **A built question's description** (2026-11-28): the open bank's and the community banks' `_description.md` is written by code as an approved question's is (`plan_form.to_description_text`: the plan's sections untagged, DESCRIPTION from the parts and boxes, IMPLEMENTATION NOTES from the log and the check; `plan_from_description` gives the plan back); a community bank's carries a fingerprint mark, so a build rewrites code's text and keeps a person's edit.
- **The review** stays ours; `SmallPlanner.check_built(xml)` is its check by code (plan against built question). Design: `docs/small_steps_planner.md`.

## C · Build

### Outer loop: `planned_authoring._plan_build_and_review` (the person gates each round; the Planner's own retries capped)

A retry the Planner sends in the review's opening turn, before the person says anything (`decided_alone`), counts as a round alone; after `MAX_ROUNDS_ALONE` (2) in a row the next one is held: the chat says so (`rounds_alone_held`), and the Planner hears why with the person's next words, which reset the count (`agents/planning_session.py`; Michele, 2026-11-01: "cap automatic loops").

Ours' build gets the code tools its pipeline file turns on (`_author_tools(block_settings)`, as `build_blocks.build` passes them). Until 2026-11-26 `planned_authoring` called `build_question` without them, so in the app ours had none of its tidies, desk or examples; the bench, which passed them, measured the desk. `tests/test_start_from.py` holds it.

**Starting from a similar question** (since 2026-11-26; `_start_from_origin`, round 1 of a new question in ours, when the log holds a `started from` entry, `agents/plan_origin.py`): the origin's question is read (the open bank's clone, or the person's bank by name), its `<name>` made the new question's and its `<idnumber>` dropped. The locked plan **unchanged** (`plan_origin.unchanged`: its sections as start_from saved them, whitespace and REFERENCE POINTERS/ADDITIONAL LANGUAGES not counting): `build_question(..., existing_xml=origin, as_is=where)` checks it as it is through `check_with_engine` (stamp, answers tried on every variant and kept as tests, render and tests; then the checked seeds deployed), no Author call, `deviations` "Built as it is, from …"; a failing check goes to the Author with `AS_IS_FIX_INSTRUCTION` (DRAFT). **Changed**: `start_from=WholeChoice(origin, what changed)` comes first in the Author's reference under `PROPOSED_WHOLE`; the desk searches as always (`whole_examples` on in ours, one whole a lookup). The XML reaches the bank only through the build's one commit, import-safe and stamped, and the students and the review run as for any build.

1. `_confirm_before_build_round`: a pause only if the Planner has just changed the Author on/off setting.
2. `_plan_edited_by_hand`: a hand-edited plan file wins, and a new "plan locked" is committed.
3. `session_draft.read_current_draft`: branch XML → fields view (`question_fields_bridge.render_fields_view`), plus metadata and `ReferenceCache`. A new question gives empty fields.
4. `retrieved_authoring.build_question`. The instruction is the Planner's `feedback_to_author`, or a default "Write…" / "Revise…".

### `retrieved_authoring.build_question`

- **Author switched off:** `_check_existing_draft` re-checks the branch draft with no model call.
- **Retriever** (`retriever.select_references`, tool `select_sheets`, a terminal tool):
  - sheets are pasted verbatim, without their front matter;
  - skipped when the plan and suggestions are unchanged.
- **`plan_answer_tests.answer_test_notes`:** the sheet entry for each answer test named in the plan goes next to the plan; `without_entries` removes it from the pasted sheets.
- **Then** `authoring_loop.propose_and_validate_question`, with a closure that re-runs the Retriever in fix mode.

### Inner loop: `authoring_loop.propose_and_validate_question`, `MAX_ROUNDS = 3`

Steps 3–8 are three public functions since 2026-11-25, shared with the conductor (`agents/conductor.py`, the build run from the person's own CLI): `read_reply` (step 3), `check_fields` (steps 4–5, with the code tools' tidy) and `check_with_engine` (steps 7–8's stamp, observation, unseen marks and `check_question`). The round's bookkeeping (free retry, stuck error, rounds) is each door's own, to the same limits.

For each round:

1. **Round > 1 after a STACK failure:** the Retriever runs in fix mode, or with the docs reader on the desk's `for_failure`. What is new (`new_reference`: sheets not given already, and the desk's quoted lines, which `sheets_not_in` alone dropped until 2026-11-25) is added in the retry message. Round 1's sheets stay in the cached system tail, byte for byte.
2. **Author** (`question_editor.propose_question_change`):
   - system prompt = `author.build_author_system_prompt` (parts + rules); tail = sheets + `ReferenceCache.preamble`;
   - reply = full fields or a JSON diff `[{old_string,new_string}]`, plus `DEVIATIONS:`;
   - tools: `read_reference_file`, `read_issue`, `read_material`, `search_materials` (`author.AUTHOR_TOOLS`); the materials' names close the tail (`_join_reference_sections`, since 2026-10-23).
   - **notes from the person** (`agent_notes.py`, since 2026-10-22): a note typed during the build is read at the Author's next step, after its tool results, or at the end of its next call's message (the next attempt, or the next round). A note once read is repeated in every later Author call until the review, since each attempt is a fresh call with no history. Nothing is cancelled.
3. **`parse_proposed_change`**, then `edit_apply.apply_edits` for a diff (a miss shows the nearest text). An empty diff against a failure is refused.
4. **`forbidden_names.fix_forbidden_names`:** exact fixes in place (`key`→`key_1`, `random(`→`rand(`, `stack_include_contrib`→`stack_include("contribl://…")`), echoed in the deviations and to the Author.
5. **`_check_locally`**, i.e. the public `local_checks` (table below; also the MCP tool of that name, 2026-11-24), including assembly by `apply_fields_to_xml`.
6. **One free retry per round** for a format or local failure. A second failure uses up the round.
7. **`qtest_observation.observe_qtests`:** one `/test` on the check seeds, after `bank_settings.stamp_stack_version` stamps the draft with the bank's STACK version (2026-11-24; the stamp decides whether the cases expect a whole route).
   - Model answers below full marks → the round fails, and the problems become the retry feedback. Since 2026-11-29 each variant's line names only the PRTs that missed, the node as the fields number it (`NODE 1 false (FacForm)`: the notes count from 1, the fields from 0), the model answer as the engine typed it on that variant, and STACK's own feedback, which leads with the answer test's reason ("Your answer is not factored. … take out a common factor"); `Observation.missed_tests` keeps the (PRT, answer test).
   - **Warnings, never failing the round** (since 2026-11-26, Michele; `EngineChecked.warnings`, carried to `AuthoringResult`/`BuildResult.warnings`, the Planner's summary under `WARNINGS_HEADING` and the build card's "Passed, with things to look at", `stack_api/check_warnings`): a clumsy but right display (`display_check.COSMETIC_KINDS`: a coefficient 0 or ±1 printed, a sign twice, a bare negative factor; `split_display_problems`, in `check_question`; with a blocking display problem they go with it); a route with marks no test case reaches (below); and variants where a named mistake equals another answer the tree names, at most `DROPPABLE_SHARE` (a fifth) of those tried, left out of the deployed seeds (`Observation.drop_seeds`, `with_deployed_seeds` before the check); more, and the round fails asking for the draw to be restricted, as before. Per-variant test cases for draw-dependent routes were discussed and are not built.
   - Otherwise, when the engine answered, **`answer_probes.unseen_mark_problems`**: a route that gives marks (score > 0, or a variable score) that no test case reaches, the build's own cases included: a warning since 2026-11-26 (it failed the round from 2026-11-09); the Author is asked for a case reaching it, worked out from the question, not from the PRT (2026-11-09); a route a named mistake reached on some variants only, in the table for the review, counts as seen (`Observation.seen`, 2026-11-24 night: no fixed case can reach a route that depends on the draw).
8. **`stack_api_client.check_question`**, logged by `api_check_log.log_check`.
   - **Connection error:** `api_unreachable`.
   - **Pass:** `seed_choice.deploy_checked_seeds` deploys the checked seeds with distinct notes (issue #60, 2026-11-24), then `AuthoringResult`.
   - **The same messages on two consecutive failures:** `stuck_error`.
   - **Otherwise:** the STACK messages become the next round's feedback.
9. **All rounds used:** `exhausted_rounds`, renamed `author_failed`.
10. **Every failed round** adds a `RoundFailure(round, text)`, quoted verbatim to the Planner.

### Checks before the STACK-API (all block; the Author is re-asked)

**The list of the build's steps** (since 2026-11-26, issue #66): `agents/pipeline_steps.py`, which the Pipeline page draws (each step's place, kind and group; the person's moments) and from which `local_checks` and Small steps' `_local_problems` run the checks on the fields (`run_checks`). A step the build calls that isn't listed fails `tests/test_pipeline_steps.py`. The table below is the detail; the list is the order.

**The checks every build runs** (since 2026-11-29, Michele: "a set of things we apply to every pipeline"; the checks on by default, the rest tools a pipeline turns on or not): `EVERY_BUILD` in `agents/pipeline_steps.py`, the local checks, the engine's part and the record for the review. Every block's `ORDER` must hold them (`tests/test_pipeline_steps.py`); the Pipeline page marks each "every pipeline's builds run it". The engine's part is one function for every block, `authoring_loop.check_with_engine` (ours, the conductor, and Small steps since that day). Its `missed_before`, one set per build, gathers each round's (PRT, answer test) the model answers failed on; a draft that passes without that test in that PRT is a warning for the Planner (`qtest_observation.dropped_test_warnings`, the step `dropped_test`), never a refusal.

| Check | Module | Catches |
|---|---|---|
| Reply parse | `question_editor.parse_proposed_change` | neither a diff nor fields; bad JSON |
| Empty diff | `authoring_loop.read_reply` | `[]` against a known failure |
| Diff apply | `edit_apply.apply_edits` | `old_string` not found or not unique |
| Fields | `author_fields.parse_author_fields` | unknown headers, no QUESTIONTEXT/QUESTIONVARIABLES, no INPUT, duplicates, missing TYPE/TANS/ANSWERTEST |
| Scope | `author_scope_check.check_author_scope` | stray XML, input without PRT, no QTEST, `[[feedback:X]]` to a missing PRT, node without DESCRIPTION, feedback in `display:none`, `[[elseif]]`/`[[endif]]` |
| Forbidden names | `forbidden_names.forbidden_name_problems` | names left after the fixes, with the usual alternative |
| Arity | `call_arity.argument_count_problems` | wrong argument count (842 signatures, `STACK_SIGNATURES`) |
| Integration constant | `integration_constant.integration_constant_problems` | Int node whose model answer has no `+c` (NOCONST excepted) |
| Silent marks | `silent_marks.silent_mark_problems` | a route scoring < 1 with no feedback on any branch; off when the plan says `Silent marks: allowed`; on an edit, only changed PRTs (2026-10-22) |
| Form-only full marks | `form_only_marks.form_only_mark_problems` | a route reaching full marks whose only true branches on the answer are form tests (LowestTerms, Expanded, SigFigsStrict, SameType, AddConst, Validator, NumSigFigs `[n,0]`); gates on the variant (no input in SANS/TANS) left alone; off when the plan says `Form only: allowed`, or a Small steps box counts as right whatever "has the property: …"; on an edit, only changed PRTs (2026-11-11, #29) |
| Matrix feedback | `matrix_feedback.repeated_matrix_feedback_problems` | a route leaving 2+ non-QUIET AlgEquiv nodes false on the same matrix input: one block of red entries each, disagreeing; on an edit, only changed PRTs (2026-11-06) |
| Answers too early | `answers_too_early.answers_too_early_problems` | an input's name in the question variables (outside strings/comments), where no answer exists yet; on an edit, only names the edit brings in (2026-11-06) |
| Assembly | `apply_fields_to_xml` → `question_assembler.assemble_xml` / `question_writer` → `prt_qtest_format.expand_prt_qtest_spec` | bad PRT/QTEST spec; `answer_tests.answer_test_problem` (unknown test of 41, options missing, >255 chars); `prt_score_problems`; impossible EXPECT |
| Unknown functions | `unknown_functions.unknown_function_problems` | one `/render` with `fboundp`; only when all above is clean; silent if the engine can't answer |

**More checks:**
- **Inside `check_question`:** `_find_missing_cdata` and `_find_placeholder_text` (TODO, TBC, FIXME, lorem ipsum in what students see; 2026-11-24) before sending, and `_find_leftover_castext` after `/render` (the [[jsxgraph]] frames' pages included, since 2026-10-22). Both block.
- **After `/test`:** `syntax_hint_check` blocks a syntax hint that is itself a full-marks answer (a `{#...#}` hint submitted as its value) and any `{@...@}` hint (LaTeX source in the box).
- **Last, `display_check.display_problems`** (2026-10-22): one `/render` per checked variant (4 at a time, seed 1's reused), blocking on a sign written twice (`x - -3`), a bare negative factor (`3·-2`) or an unbalanced `\(`/`\[`. Question text and worked solution only.
- **Silent fixes in `assemble_xml`:** `ensure_cdata_wrapped`, and `forbidfloat 0` on float-graded inputs.

### STACK-API (`stack_api_client.py`, `STACK_API_URL`, default `localhost:3080`)

- **`POST /render`:**
  - `check_question` on one seed;
  - the unknown-functions probe;
  - the Planner's `show_question`.
- **`POST /test`:**
  - `check_question` on seeds 1–10 when the question is randomised, in groups of up to 20 checks, 4 in parallel, 60 s timeout;
  - `_cases_passing_alone`: a failed case is re-run alone and counts as passed if it passes there;
  - the syntax-hint check;
  - `observe_qtests`;
  - the `answer_probes` fallback;
  - the Planner's `try_answer`.
- **Severity in `check_question`:**
  - **blocking:** a full-marks expectation not met, or an expectation that can't be read;
  - **anything else:** becomes a `QtestObservation` for the review.
  - Before any check, `explicit_specificfeedback` is added.
- **`/validate` and `/grade`:** only the previews (`webapp/server/preview.py`, `ui/technical_info.py`, the browser) and `tools/compare_stack_servers.py`.

### Observed qtests (`qtest_observation.observe_qtests`, since 2026-10-21)

- **Tried:**
  - the Author's QTEST cases without EXPECT;
  - every input at its model answer, by type (a choice input's correct option, Parsons blocks), always, even when a case of the Author's already submits them (then not kept twice); where the question variables write `""`, an algebraic, numerical or units model answer that is the empty string is typed as a blank box, `EMPTYANSWER` (2026-11-06);
  - algebraic, numerical and units model answers expanded, factored and simplified, and 0; since 2026-11-29 two partly factored forms of a product, its number put back into a bracket (`x*(2*x+10)`) and its leading number taken out with the rest expanded (`25*(x^2-4/25)`), for the Planner to judge in the table (`definitions/checks/answers_tried.json`; anything not a product comes back as it is and is left out as a repeat);
  - a choice input's first and last wrong option; a checkbox with a right option left out and a wrong one added; a Parsons answer with its last two blocks swapped (`_NEAR_MISSES`, 2026-10-22);
  - each question variable a PRT node compares the input with (the plan's named mistakes), expected on its own node;
  - from Ben Davies's kit (2026-11-24): the model answer plus 1, a matrix with one entry off, a letter in every cell of a numeric matrix (must be refused, kept expecting `NULL`), an algebraic answer times a letter the question never uses (no full marks on the PRT grading that input alone), follow-through computed from the tree (full marks on its PRT).
- **One `/test`,** test-case numbers from 9301.
- **Kept:**
  - an outcome that is the same on every seed becomes a `<qtest>`;
  - one that changes with the variant is reported to the review, not kept;
  - the expected note is the whole route of node notes when the stamp is STACK 4.13 or later (`bank_settings.checks_full_routes`), else the last note.
- **Blocking:** the model answers of PRTs whose inputs all have a model answer must score 1, a PRT that reads no input included (2026-11-06); a numeric matrix marking a letter; full marks for an answer times a new letter; a follow-through answer below full marks; a named mistake caught by another node, on every variant or some (2026-11-24; one giving the right answer on some variant is a table line for the review).
- **It also builds the "answers tried" table.** `answer_probes.unreached_routes` adds the routes no test reaches. `answer_probes.answer_probes` (one seed) is only a fallback.

### Result and commit

- **`BuildResult`:**
  - succeeded, final_xml, final_fields;
  - stopped_reason (`passed` / `author_failed` / `stuck_error` / `api_unreachable` / `author_disabled` / `disabled_check_failed`);
  - rounds_used, selected_references, deviations, round_failures, observations, probes.
- **Nothing is written during the build.** Afterwards `session_draft.commit_build_result` → `question_bank.commit_progress` makes one commit: the XML through `make_import_safe` and the bank's settings (`bank_settings.apply`: the `<stackversion>` stamp, the feedback moved to the end when the bank wants it; 2026-11-24), plus an "author" metadata entry. On a pass, `push_and_open_pr` updates the PR body.
- **`summarize_build_result`**, the message to the Planner:
  - the verdict, with every failed round's engine text;
  - numbered observations;
  - the score routes per PRT (`describe_score_routes`), then the answer tests the plan names (`plan_answer_tests.named_tests`), then, said by code, those no node uses and those used that the plan doesn't name (`plan_reader.answer_tests_used`, since 2026-11-05);
  - the draft read back as a plan (`plan_reader.read_back`, since 2026-11-05): the values drawn, per part its box (each box, when a part has several: the text's labels group them, 2026-11-06), what counts as right, its right answer, follow-through, and the answers with their own feedback and scores;
  - what the student sees first;
  - the table of answers tried;
  - the draft XML;
  - the deviations;
  - the notes sent during the build (`agent_notes.review_notes_text`): to the Author, read or not yet, and to the Planner, which reads its own here. A note the Author hasn't read yet stays waiting for its next round. A round's start closes the notes already read (`begin_round`: a Planner note read while planning is not listed again).

### The students (`agents/students.py`, since 2026-10-22, session 3)

After a build that passed, before `review_ready`:
- **The two students** (`run_students`), each switched on in Settings, at the same time (each thread in a copy of the run's context, so Stop, notes and the cost journal follow):
  - the **Breaker** solves the question, then tries odd but correct forms, traps and other variants;
  - the **Typical student** makes the usual mistakes and judges the feedback.
- **Blind, by code** (`agents/student_view.py`, `BlindQuestion`): the XML is kept inside the object; the tools `show_question`, `check_answer`, `submit_answers` answer with what a Moodle student sees (`/render`, `/validate`, `/grade` through `StackApiClient.ask`): inputs as boxes (options for a choice input, a grid for a matrix; a dragged or drawn input is named and left out), the mark and each feedback box, the worked solution after the first submission of a variant. Never the question variables, model answers (`samplesolution`), PRT names, answer notes, question note or plan. Variants are the check's seeds 1–10 for a randomised question. At most 20 submissions; one `submit_answers` or `check_answer` call carries up to 10 (`tries`, `checks`; the single form a model may still send is read too), each reply headed with what it was (since 2026-11-02: before, about 19 model rounds and 85 s per student).
- **Findings:** each student ends with `report_findings` (ended by `stop_when`, so a refused report leaves it its turn), at most 5 (`maxItems`, and cut in code), numbered F1… across both; a list sent as a JSON string, or one finding as a dict, is read too. A finding with answers is re-submitted by the code (`replay`), and STACK's reply goes with it. A student's call has `2 × 20 + 10` tool rounds; one that stops without reporting is asked once more with only `report_findings` (what it tried, with STACK's replies); still nothing, or a failure, and the summary names it as "didn't report", never as a clean pass. The first report is refused once when a finding `about` a mark or the feedback has no answers; the second is taken as it is. There is no minimum of answers or variants; the start message says how many variants the question has, and carries variant 1 (one round saved). **A minute each** (`TIME_LIMIT`): after it, every tool answers "Time's up", the turn ends, and the student is asked once to report with what it tried (`REPORT_IN_TIME`); the status line says "Trying the draft as students would (about a minute)". The text views (both students' and the Planner's `show_question`, `review_checks._as_text`) drop the braces STACK puts around an inserted value in the maths (`A({-6}, {3})` reads `A(-6, 3)`).
- **No PRT names:** a `[[feedback:prtX]]` tag left in STACK's reply (the feedback below the question, the worked solution) reaches the student as `[feedback N]`.
- **Kept findings re-run:** the findings an earlier review confirmed (the question's log, entries `students · confirmed findings`, one JSON line each) are re-submitted on the new draft, free (`replay_kept`).
- **The summary** (`findings_text`) goes just before the notes, through `summarize_build_result(..., students=…)`. The session's board (`agents/finding_board.py`) is opened with the findings for this review.
- In tests the students get no backend (`conftest.no_students_unless_asked`).

## C2 · Build in another pipeline (since 2026-11-02)

- **Pipelines** (`agents/pipelines.py`): ours in `definitions/pipelines/<name>/pipeline.json` (`standard`, `small_steps`), a person's own in `my_pipelines/` (`MY_PIPELINES_DIR`, the data folder in the desktop app; never under one of our names). A file names its agents, the arrows it adds to their `hands_to`, the code tools it turns on (`tools`, from `agents/code_tools.py`: code that mends or checks an agent's reply, no model; belonging to no pipeline, and only those its block calls), and its build block with that block's settings, checked when read (`PipelineProblem`). The one in use is `PIPELINE` (`.env`/`settings.env`), `standard` when unset; no screen chooses it yet.
- **The switch** (`_plan_build_and_review`): at a question's first build round `build_blocks.choose(new_question=not branch_fields)` picks the block and keeps it for every later round. `author` calls `build_question` exactly as before; another block goes through `build_blocks.build`. Small steps builds new questions only: an edit, or a plan whose answer box it doesn't make (the Maxima author's `UNSUPPORTED`), goes to the Author, and the review's deviations say so. With the Author switched off no agent builds, as in ours.
- **Small steps** (`agents/small_steps.py`; formats and code-written parts in `agents/small_steps_format.py`; design in `docs/small_steps_pipeline.md`). No tools, no Retriever: each agent's sheets are fixed by its job (`SHEETS`), in its system tail.
  0. **The variants designer, with the block's `variants` setting on** (off by default; not with the sheet; since 2026-11-06, `definitions/agents/variants/`): before the core, from the plan alone, it writes which draws make a fair exercise, as numbered lines: ALWAYS (a condition every variant meets: no value that skips the method, nothing that breaks the question, each mistake unlike the answer) and VARIES (an outcome that changes, how often each value). The Maxima author gets them under THE VARIANTS and adds a CHECKS section, `number | Maxima` for each line (`parse_checks`; a missing one is re-asked free). Once the engine accepts a core (a candidate's own check too), code runs the checks on 50 draws in one render (`agents/variant_checks.py`, the question variables wrapped in one function called by `makelist`): an ALWAYS line false on a draw, or a VARIES line with one value on every draw, goes back to the Maxima author with the draws; the counts are kept. What the text author's reading finds on the drawn values goes to the designer first: it changes its lines (then the Maxima author redraws with the reader's words), or replies KEEP, which drops the reader's point only when code's counts show every VARIES line taking more than one value (a note for the review says so); otherwise the Maxima author is asked as before. Nothing is chosen or dropped among the draws.
  1. **The core, at most `core_rounds` (3):** with `core_candidates` above 1 (3 in Small steps' file), that many cores are asked at once and the first the build's checks and the engine accept on its own is kept (`_core_by_candidates`; UNSUPPORTED when most say it). the Maxima author writes QUESTIONVARIABLES (rows, `name | Maxima expression | what it is`, which code writes as `name: expression;` line for line, `variable_rows`; the text author reads each with what it is, `with_meanings`), ANSWERS (`ans1 | type | ta1 | meaning`, type from `input_types`: algebraic, numerical, matrix, and since 2026-11-02 radio, dropdown, checkbox, whose model answer is the options list and whose grading, input settings and test values code writes, `model_value`) and MISTAKES (`m1_1 | ans1 | score | meaning`); the text author writes QUESTIONTEXT showing only those variables (`castext_problems`: each `{@…@}`, `{#…#}`, `[[if test]]` holds one defined name) and asks for any it lacks (`NEED name | what`), which the Maxima author adds (`ADD`, never redefining). Code writes the note (the drawn values), the inputs and a PRT asking only "is it the model answer?"; the local checks, `observe_qtests` and `check_question` run on it; a failure goes to its owner (`_owner`, from the engine's words: question variables to Maxima, question text and display to the text author). Once the engine accepts the core, each named mistake is checked against its model answer and the other mistakes of that answer on every variant (`_mistake_collisions`: STACK's `ATAlgEquiv` evaluated in a probe of the question text), a collision going back to the Maxima author with the variants. Then the text author reads three variants as STACK renders them (`OK`, or `FIX` lines marked `text:` for itself or `values:` for the Maxima author), and once per build the blind solver (switchable) answers variant 1 from the rendered text; a disagreement (`_grade`, its PRT's score 0) goes to the Maxima author, which replies `KEEP` (noted for the review) or fixes the core.
  2. **The rest, in parallel:** per answer the Maxima author's grading (`CHECK: <test> [options]` or `CHECK: flag` with `ok` in FEEDBACKVARIABLES; optional `FOLLOW` flag, `is_m1_1` flags, `ALSO RIGHT` recipes, `FORBID`), then the text author's feedback per slot (`follow`, each mistake, `wrong`); the worked solution; their NEEDs added by the Maxima author.
  3. **Code writes** the PRT in one shape (`prt_block`: node 0 right; then FOLLOW at full marks; then one node per named mistake with its score and feedback; else 0 with the `wrong` hint), the inputs (`FORBIDWORDS`, and `inf,minf,infinity,und,ind` on a numerical one) and the test cases (`qtest_blocks`: the model answers, each ALSO RIGHT at full marks, each mistake on its own node).
  4. **The check, at most `check_rounds` (3):** the local checks (scope, forbidden names, arity, integration constant, silent marks, form-only full marks, assembly, unknown functions), then the engine's part every build shares, `check_with_engine` (since 2026-11-29: the STACK version stamp, `observe_qtests`, the warnings and the variants left out, `check_question`; its warnings reach the review through `BuildResult.warnings`; after a pass the checked seeds are deployed as in ours unless `choose_seeds` chose them); a named mistake missing its node is the grading's to fix while rounds remain. A failure goes to its owner's step (`grading ansN`, `feedback ansN`, `solution`, `text`, `core`, `additions`), else the **diagnostician** names the step and the fix. The same failure twice: `stuck_error`. A reply that doesn't read (or breaks the text author's rule) is re-asked, free, `format_retries` times (`_ask`; 2 in Small steps). With the `tidy_maxima` tool on (`agents/maxima_tidy.py`, in Small steps' file), the Maxima author's QUESTIONVARIABLES, ADD, FEEDBACKVARIABLES and test options are mended first where they have one reading (`≠`, `π`, backticks, a missing `;`), a loose CHECK line is read (`PartFrac, x`), and what's left (prose, an open bracket, a test's missing options) goes back as a reply that didn't read, with its line; what code mended goes to the review's deviations. With `tidy_castext` on (`agents/castext_tidy.py`), a missing `[[validation:ansN]]` or `[[feedback:prt_ansN]]` is placed by code, and a `{@a@}` after a sign with `a` able to be negative goes back free (question text, feedback, worked solution). With `golden_examples` on (`agents/golden_steps.py`), the core, each grading and the question text are asked with two solved examples of that step from the most similar finished questions (`reference/examples/golden_steps.json`, built locally by `tools/build_golden_steps.py`), never the question itself.
  - The result is a `BuildResult` as the Author's: `round_failures` tagged with their step, the observations, the answers-tried table.
  - **Since 2026-11-05**, with their tools on (Small steps' file turns on the first three): `maxima_eval` (`agents/maxima_eval.py`) answers the Maxima author's `EVAL:` lines from the local engine in `_ask`, like ASK lines (since 2026-11-29 the AI author's block too: its `try_maxima` tool, question variables and an expression, answered by `run_evals`; off in ours); `choose_seeds` (`agents/seed_choice.py`) runs in the check before the tests, deploying only draws where every test case passes and every note differs (the stored question keeps them; too few: counts to the Maxima author; the right answer wrong on over a quarter of the draws: the grading's); `mistake_check` (`agents/mistake_check.py`) has the solver recompute each named mistake from its description after the blind solver, a disagreement going back like the solver's; `nearest_question` (`agents/nearest_question.py`, off) puts the library question nearest the plan's goal into the first core message.
- **The bench:** `tools/author_bench.py --pipeline small_steps` (`--models` for every step agent, `--step-models agent=model` for one; `--dry-run` scripts the four agents; `--user-rounds N` rebuilds a failed case with a simulated teacher's answer, `tools/author_bench/simulated_user.md`). `tools/failure_kinds.py` counts a run's failures by step and kind.

## D · Review

- **The conversation.** `planning_session.run_review_conversation`, seeded with `REVIEW_RESULT_INSTRUCTIONS_TEMPLATE` ("The approved plan was built…"). Its instructions are `7_review.md`: the critic paragraph adopted on 2026-10-22, then six checks, one at a time:
  1. the tests against the plan;
  2. what the student sees;
  3. the answers tried;
  4. the score table;
  5. the maths and display;
  6. the house rules and FEEDBACK.
- **Rules of the review:**
  - on a failed build, start from the engine's quoted error;
  - the same error repeated means a person should look;
  - check with `try_answer` / `show_question` before stating how the draft grades or shows something;
  - every qtest observation is settled with the user as "intended" or "bug";
  - each student finding gets a verdict with `judge_findings` (`agents/review_checks.py`): "defect" or "not_a_defect", with a reason, on the session's `FindingBoard` (the review card shows it as it comes); a finding STACK's re-run shows is a fault in STACK or this app also goes to `report_problem` (the line in `7_review.md`, a draft of 2026-10-22).
- **A reply that says "merged" with no decision recorded** (`claims_a_merge`, 2026-10-22): the Planner is told once (`MERGE_CLAIM_NUDGE`, or `_BUTTONS` in the web app); if it still claims it, the person sees `MERGE_CLAIM_NOTE`.
- **Person.**
  - The interactive preview (`ui/interactive_preview.py`, `webapp/server/preview.py`).
  - A verdict per observation.
  - Their own verdict on a student's finding (the `mark` command with `finding`), overruling the Planner's; "" takes it back.
  - Hand edits:
    - `human_edit.py` / `editor_store.py` → `commit_human_edit` ("Human edit:" prefix);
    - a question with no branch gets one off main, with no issue (`save_targets_for_question`, `open_session_for_save`);
    - the Planner sees a BRANCH UPDATE; the Author reads the edit as the new draft next round.

## E · Decision (`_plan_build_and_review`, after `submit_review_decision`)

- **Enforced by the executor** (`planner.py`, `build_review_signal_executor`):
  - every observation needs a verdict before APPROVE or REJECT;
  - an invalid input can't be "intended";
  - APPROVE can't carry "bug";
  - APPROVE after a failed build becomes REJECT;
  - APPROVE needs every student finding judged and none standing as a defect (`FindingBoard.approve_problem`; the Add to bank button is checked the same way in `check_decision`).
- **In the web app** only the Add to bank button approves (`interface_decision.only_buttons_approve`, `check_decision`).
- **The review mark** (`agents/question_review.py`, since 2026-11-11, #28): just before each approved merge, a fingerprint of the exact question (its XML tidied: layout, attribute and sibling order, CDATA, `<tags>` and `<idnumber>` don't count) is committed on the draft's branch at `reviews/<path>.json`, so it goes into main with the PR. After a review (`planned_authoring`'s APPROVE): by the Planner, and the person when only the button approves; the editor's Add to bank (`app_service.add_to_bank`) and In progress's (`requests_routes.merge_draft`, from a scratch clone, `commit_review_marks_on_branch`): by the person. The Guide's admin `merge_branch_to_main` writes none. A mark that can't be written never stops the merge. It follows its question: a move or a delete (`bank_admin.check_change`) moves or removes it in the same commit, and so does an old flat question's move into its own folder (`_migrate_flat_question_to_folder`). A question already in the bank can be marked by hand: **Mark as reviewed** on its page (`POST /api/banks/{bank}/review`, `app_service.mark_reviewed`), one commit to main as the person, refused when the bank holds a newer version than the page showed. The bank list and the question page show Reviewed / Changed since review / Never reviewed (`BankBrowser.reviews`, read with the XML in one pass; `components/ReviewBadge.tsx`); warn only.
- **Its own tests, on what would go in** (`agents/own_tests.py`, since 2026-11-02): before any add, STACK's check runs on the exact XML going in, with the marks kept as STACK gave them written into their tests, on every variant; any test still failing (a blocking failure or an observation) refuses the add with the tests listed in words, and **Add anyway** is the person's own act. The review's button asks the session's `ReviewTests` (opened by `run_review_conversation` with its draft) from `run_host._decide`; the Planner's own APPROVE, off the web app's road, is refused by the executor unless `add_anyway`; a draft's Add to bank (`requests_routes.merge_draft`) and the hand editor's (`app.add`) read it from `_check`'s `failing_tests`; the Guide's `merge_branch_to_main` (since 2026-11-04) checks each question whose own file the branch changes (`concierge._questions_to_merge`, `own_tests.merge_refusal`), unless `add_anyway`. A batch row's Add to bank again isn't asked again. An add made anyway is said in the question's log ("Added anyway…").
- **APPROVE:**
  The decision's own commit, and every commit below until the merge, is made without a push (`push=False`): the merge's one push sends them (2026-11-30).
  1. `qtest_confirm.apply_confirmed_expectations`, and a commit;
  2. `multilingual_pass` if languages were named (it reuses `build_question`, plus a second review);
  3. the final description (`final_description`, or `describe_final_question`) into the plan file. On the web app's road the Planner's APPROVE set aside for the button keeps its description, and the button's APPROVE on the same draft uses it (`run_review_conversation`), so no second call;
  4. the review mark;
  5. `merge_pr`: the merge made here, on git's objects alone (`_merge_by_push`: `merge-tree --write-tree`, `commit-tree` with GitHub's message and the issue-closing line), and one atomic push that moves main and deletes the branch; GitHub marks the PR merged and closes the issue itself. The PR's title and text are set by a thread alongside (`_update_pr_text_alongside`), joined before it returns. Main moved meanwhile: the push is refused, main fetched, the merge made again; the same lines changed on both: `MergeConflict`, nothing sent. A protected main: `push_if_ahead`, then GitHub's merge (`gh pr merge --merge`) and a fetch, as before. Then the tidy-up (the draft's folder, tried 3 times; its local branch), whose failures are only logged (`tidy_up_left`); a folder left is swept once the PR is closed. Pushes and merges on one bank take turns under the new-question lock (`_bank_writes_take_turns`), which a worktree shares with its clone. The editor's Add to bank (`app_service.add_to_bank`) goes the same way: its edit (on a draft with its PR) and the mark left local, then `merge_pr`; not merged, the edit is pushed to its draft.
- **Any decision but ABANDON, with a finding standing as a defect:** the defects are kept in the question's log (`keep_entry`, a commit "Review round N: students' findings confirmed"), to be re-run on every later build.
- **REJECT:**
  - `feedback_to_author` plus the "bug" observations and the confirmed findings (`_defect_text`: what was submitted, STACK's reply, why it is wrong), word for word, become the next instruction;
  - `plan_changed` → a new "plan locked";
  - `keep_draft=false` → a revert commit;
  - then the loop runs again.
- **PAUSE:** nothing touched; the branch and PR stay open. `keep_draft` is forced true.
- **ABANDON** (`_handle_abandon`): asks whether to delete the branch; if not, a revert commit; then `close_pr`, and `delete_branch` on yes.
- **Then** back to the Concierge (`describe_session_outcome`, `describe_session_greeting`).

## Human steps

1. The Concierge chat, and the explicit ask for an issue or branch.
2. The planning chat; hand edits to the plan file; approval.
3. The settings pause before a round (only after an agreed Author on/off change).
4. The review: preview, verdicts, Add to bank / Keep / Discard, or changes asked in the chat. In the web app the review card asks each observed answer in plain words ("Should this answer get full marks?" Yes / No; the test and PRT names under Details, since 2026-10-30); the Planner's own text is unchanged.
5. Hand edits in the editor.
6. **Rules:**
   - `remember_rule` with Undo; a bank rule from an agent's guess is refused (`asked=false`);
   - bank rules go through a PR on `bank-rules/<login>` (`propose_bank_rules`, `merge_bank_rules`, `withdraw_bank_rules`).
7. **Pipeline › Instructions** (the Agents page until 2026-10-30): personal copies of parts in `my_agents/` (`MY_AGENTS_DIR`).
   - `save_my_part` refuses a lost placeholder;
   - an identical copy is deleted, a blank part means switched off;
   - `reset_my_part` restores the default;
   - agents change a copy through `instructions_tool.execute_edit_instructions`, only with `asked=true`.
8. **Settings** (`agent_settings.py`, `settings_command.py`):
   - model, effort and cache time (5 min / 1 h) per agent, through the UI or `/model`, `/effort`, `/agent`, `/cache`; they apply from the next turn;
   - the agents whose agent.json says `can_switch_off` can be switched off: the orchestrator, the Author and the two students;
   - a batch's limits (the Pipeline page, For all assistants › Batches, Settings > Assistants until 2026-10-30; `PUT /api/settings/batches`): questions at once (`BATCH_MAX_RUNS`, 6), in settings.env (no spending cap since 2026-11-01).
9. **Reports** (`reporting.py`):
   - `REPORT_ISSUES` (default auto) for app and instructions reports;
   - `REPORT_FIXES` (default auto): a small fix becomes a PR on `app-fix/issue-N`;
   - `REPORT_UPSTREAM` (default draft) for stack reports;
   - never on a bank repo, and refused if a report names a bank;
   - checked against open issues for duplicates.
10. **Stop** (`run_control.py`, `RunStopped`, a BaseException) at safe points. Committed work stays. A call cut short is journalled since 2026-10-22 (session 5): the backend puts what it was billed for on the RunStopped (`backend.stopped_usage`: the rounds done, plus the round in flight, its input as reported when it began, or estimated from the request's length on the OpenAI-compatible backend, its output estimated from what had streamed, about 4 characters a token, a lower bound), and the router writes one row, "<agent> (stopped)".
11. **Notes while an agent works** (`agent_notes.py`, since 2026-10-22): a run's `NoteBox`, a queue apart from the replies, entered on the run's thread like Stop (`listening_for_notes`). Both backends hand an agent its notes at the start of a call and after a round of tool results (`take_notes`), never on a call that ends at its decision. The person sends them to the Author or the Planner while a build runs. A note belongs to its question: when a question's session ends (`_run_one_question_session`) and when the translation pass starts, the box's notes are closed (`close_notes`), so the next question's agents, or the translating Author, never read them. A call with no history (the Author's attempts) is given its notes again until the review; a conversation (the Planner) is not: the backend puts the notes a call read on `AgentResponse.notes_read`, and `planning_session` keeps them in the history with the turn's message (`_kept`), so a note is read once and stays where it arrived (session 5). The orchestrator's words to a Planner go through `RunHost.message_from`: a message marked "Message from the orchestrator (not the person)" (`AgentRun.say_from`, record `orchestrator_message`) when the Planner waits, a note with `sender="orchestrator"` when it works.

## The onion: how instructions are put together

1. **`definitions.agent_prompt(agent, **placeholders)`:** the numbered parts in order. `n_name.md` becomes `## Name`; a numbered folder becomes a "Group: Name" prefix. A personal copy replaces the default; blank parts are dropped; placeholders are filled in one pass.
2. **`rules.with_rules(prompt, bank_root, include_bank, can_ask)`** adds "## Rules from other layers": the non-empty layers in the person's order (`rules_order.json`, later wins):
   - `bank` (`bank_rules.md` on the bank's main);
   - `mine` (`my_rules.md`);
   - `mine_bank` (`my_rules_by_bank/<bank>.md`).

   With two or more layers, a line tells the agent to ask the first time two of them disagree. With every layer empty, the prompt is unchanged byte for byte.
3. **Who gets which layers:**
   - Concierge: mine only (`concierge.py:1059`; `read_rules` reads a bank's);
   - Planner: all (`planner.py:96`);
   - Author: all (`author.py:73`). Whether it gets `can_ask=False` is unverified;
   - Retriever: none.
4. **Innermost** is the request itself: the issue (in the Planner's prompt tail) and the plan.

## Agents and default models (`agent_registry`, one list)

Since 2026-10-22 (session 3) each agent is registered once, by its folder: `definitions/agents/<agent>/agent.json` gives its name, role, place in the order, default model and effort (and the xAI-only ones), whether it can be switched off, and its placeholders. `agents/agent_registry.py` reads them, and every list follows: `agent_settings.AGENT_NAMES` / `RECOMMENDED` / `XAI_ONLY` / `TOGGLABLE_AGENTS`, `definitions.PLACEHOLDERS` and `agent_names()`, the Pipeline page and Pipeline › Instructions (`webapp/server/settings.py` `AGENT_ROLES`, an on/off box for each switchable agent, `assistants.json`'s `enabled` map; the older `author_enabled` is still read), the status line, the reports, the build card. `tests/test_students.py` checks this table and the graph name every agent.

| Agent | Model, effort | Parts | Off switch |
|---|---|---|---|
| Guide | Sonnet 5.5, low | 1_job, 2_talk, 3_remembering_and_reporting | no |
| Coordinator | Sonnet 5.5, low | 1_job, 2_how_this_app_works (drafts, 2026-10-22) | yes |
| Planner | Sonnet 5.5, medium | 1_job … 7_review | no |
| Reference picker | Haiku 5.5, low | 1_job | no |
| AI author | Sonnet 5.5, low | 1_job, 2_worked_example, 3_teaching_choices, 4_writing_style, 5_STACK/{1_question_text, 2_question_variables, 3_inputs, 4_grading, 5_tests}, 6_reply | yes |
| Tricky student | Sonnet 5.5, low | 1_job (draft, 2026-10-22) | yes |
| Typical student | Haiku 5.5, low | 1_job (draft, 2026-10-22) | yes |
| Variants designer | Sonnet 5.5, low | 1_job (Small steps, with the block's `variants` setting; draft 2026-11-06) | no (the setting) |
| Maxima author | Sonnet 5.5, low | 1_job, 2_core, 3_question_variables, 4_additions, 5_grading (Small steps, 2026-11-02) | no |
| Text author | Haiku 5.5, low | 1_job, 2_question_text, 3_reading, 4_feedback, 5_worked_solution (Small steps) | no |
| Blind solver | Haiku 5.5, low | 1_job (Small steps) | yes |
| Diagnostician | Sonnet 5.5, medium | 1_job (Small steps) | no |
| Docs finder | Haiku 5.5, low | 1_job (Small steps, draft 2026-11-04) | no |
| Docs reader | Haiku 5.5, low | 1_job (Small steps, draft 2026-11-04) | no |
| Plan router | Haiku 5.5, low | 1_job (Small steps' Planner, draft 2026-11-05) | no |
| Plan listener | Haiku 5.5, low | 1_job (Small steps' Planner, draft) | no |
| Plan drafter | Haiku 5.5, low | 1_job (Small steps' Planner, draft) | no |
| Plan voice | Haiku 5.5, low | 1_job (Small steps' Planner, draft) | no |
| Plan reader | Haiku 5.5, low | 1_job (the plan library, offline; draft) | no |
| Ben's planner | Sonnet 5.5, high | his textbook-planner, then 1_job (Ben system demonstration, draft 2026-11-25) | no |
| Ben's author | Sonnet 5.5, medium | his textbook-author, then 1_job (draft) | no |
| Ben's reviewer | Sonnet 5.5, medium | his textbook-reviewer, then 1_job (draft) | no |
| Ben's enricher | Sonnet 5.5, medium | his textbook-enricher, then 1_job (draft) | yes, off by default |
| Description keeper | Haiku 5.5, low | 1_job (after a hand edit is added to the bank; draft 2026-11-29) | no |
| Analysis reviewer | Sonnet 5.5, medium | 1_job (the analyze skill's reading of each question, `agents/bank_analysis.py`; draft 2026-11-30) | no |
| Gaps reader | Opus 5.5, medium | 1_job (what an analysed set is missing; draft 2026-12-01) | no |
| Bank organizer | Sonnet 5.5, medium | 1_job (the Analysis pipeline's groups for review; draft 2026-12-01) | no |
| Group reviewer | Sonnet 5.5, medium | 1_job (a group of questions read in order; draft 2026-12-01) | no |

The five plan agents are Small steps' Planner's (section B2; the bench measures them on GLM-5.3 Flash, the Small steps loops' model). The seven before them are the Small steps pipeline's (section C2); their defaults are a starting point for the bench's ladder, not a measured floor. The docs finder and reader run only when a pipeline turns the `docs_reader` tool on (`agents/code_tools.py`, `agents/docs_reader.py`'s `ReferenceDesk`), in either pipeline and at the same three moments, a few calls a build: at the start for the whole question, once a failed round for what went wrong, and for an author's question. The finder reads the cheat-sheets' index, never a sheet; a reader reads one part of one sheet, never the index. In ours they take the Reference picker's place and `ask_docs` takes `read_reference_file`'s; in Small steps they replace the sheets fixed by each job. The `examples_reader` tool, on its own switch, makes the solved examples one more shelf of the same desk, in the same index as the cheat-sheets (one finder call names pages and examples together, up to five), read at the same three moments, from a catalog code tagged (`agents/examples_catalog.py`; since 2026-11-26 the open bank's `index/examples_catalog.json`, else one built locally by `tools/build_examples_catalog.py` from STACK's library in `STACK_SOURCE_DIR`). The catalog is the library's exemplary or tested collections without HELM (1,248 questions since 2026-11-06, Doc-Examples left out), and the finder never sees all of it: code shortlists at most 15 per lookup (`agents/examples_search.py`: the plan's goal, plus the failure or the author's question, by rarity-weighted words and Maxima functions), and STACK's feature examples and templates are always in; a quote from an example is widened by code to its whole unit (a variables block, a PRT node, an input, a test case, a CASText block or paragraph), and Small steps reads examples with their variables as rows (`fields_as_steps`). With the `whole_examples` tool (since 2026-11-26, off in both pipelines until the Planner and the Author act on it), a reader of an example may also name a part (`PART: ans2`: the box's question text, input, PRTs and test lines, `question_part`) or propose it whole (`WHOLE` with `WHY:` and `DIFFERS:`; only for an example read in one piece, `offer_for`); the rules ride in the reader's message, never its prompt, so with the tool off a reader reads exactly what it read before. A whole choice comes first in the desk's text under `PROPOSED_WHOLE`, with its source, and is kept on `ReferenceDesk.wholes`; the CLI (`agents/conductor.py`) does the same. Both pipelines' files turn both tools on (2026-11-04; ours after the measure on the varied set: 20 of 20 against 17 of 20 with the Reference picker, at about 40% less estimated cost); the Retriever stays in ours' agents for a pipeline that turns `docs_reader` off.

The description keeper (2026-11-29, `agents/description_keeper.py`) is in no build: once a question changed by hand goes into the bank (the editor's Add to bank or a draft's; a hand edit's commit on the draft, `Human edit: <path>`, is the mark), and it has a description, the page asks `POST /api/banks/{bank}/description-check` with main's commit before the merge; one call compares the fields views' diff with the description and proposes `edits` (less than about half changes, applied all or nothing by `planner.edited_plan`), a whole description, or nothing. Shown with Apply and Leave it; Apply (`/description-apply`) is one commit on main. Never on a hand save; skipped with no key, no description, or a question new to the bank.

The bank organizer, the group reviewer, the analysis reviewer and the gaps reader (2026-12-01) are the Analysis pipeline's (`definitions/pipelines/analysis/`): ours' agents, planning and building, with an `analyze` block in front (`agents/pipelines.py`'s `ANALYSIS_BLOCKS`: questions at once, variants, readers at once). Chosen like any other pipeline; while it is in use the Guide has the `analyze` tool (`agents/analysis_chat.py`), the same steps as the skill with the app making the calls (`organize_in_app`, `read_in_app`, `group_in_app`, `gaps_in_app`) in background threads. The organizer makes the groups (each a sequence or a set), a group reviewer for each passes its questions to the analysis reviewer and its group to the gaps reader; the fixes chosen become a batch (`agents/analysis_handover.py`): the Coordinator, a Planner and the author for each question. Every answer the reviewer proposes is graded on STACK before the report shows it.

The four Ben agents are the "Ben system (demonstration)" pipeline's (2026-11-25, `docs/ben_demo_pipeline.md`): each one's instructions are Ben Davies's own role file, read from his kit at a fixed commit (`agents/ben_kit.py`, never copied here), followed by its short part of ours; `agents/ben_pipeline.py` runs them as his `/develop-section` does.

With only an xAI key the set is `XAI_ONLY`: Grok 4.6 (the orchestrator too), and Grok 4.20 non-reasoning for the Reference picker and the Typical student (`recommended_for_keys()`).

## Infrastructure

- **Models:**
  - `backend_router.build_backend`, one RoutingBackend per agent. It picks `AnthropicBackend` (`backend.py`) or `OpenAICompatibleBackend` (`openai_backend.py`: xAI, DeepSeek, OpenRouter) per call, and journals each call and its cost. Tool rounds per call: 3 by default; the Planner 12, the orchestrator 12, the Concierge 100, a student 50. On the last round a call without `stop_when` has its tools declined (`DECLINED_AT_LIMIT`) and answers once with tools off; a call with `stop_when` runs them, so a decision there is recorded, and if nothing was decided it answers once with tools off (`LAST_ROUND_NOTE`).
  - `_resolve_for_turn` re-reads model, effort and on/off every turn.
  - `model_registry.py`: Claude Opus 5.5 / 4.8, Sonnet 5.5 / 5, Haiku 5.5 / 4.5; Grok 4.6, Grok 4.20 non-reasoning; DeepSeek V4 Pro; OpenRouter Qwen3.8 27B, Qwen3.5 27B, GLM-5.3, DeepSeek V4.1 Flash, gpt-oss-120b, Kimi K3.1 Pro; self-hosted Qwen3 30B; on the person's own computer Gemma 4 12B and E2B.
  - `pricing.py`; `replay_backend.py` (cassettes in `experiments/cassettes/`).
  - Grok calls carry `x-grok-conv-id`.
- **Banks:**
  - `question_banks.py` (`resolve_bank`, `question_banks.json`, falling back to `QUESTION_BANK_ROOT`);
  - `question_bank.py`: every git/gh call, worktrees, `start_editing_session`, `commit_progress`, `push_and_open_pr`, `merge_pr`, `close_pr`, `delete_branch`, `resume_editing_session`, `list_unfinished_sessions`, `prune_stale_worktrees` (never a worktree made in the last 30 minutes), issue operations. A draft's push refused because a colleague pushed first catches up and pushes again; when both changed the same lines, the draft keeps the colleague's version, this copy's commits stay under a local `refs/kept/...`, and the run stops on `DraftChangedElsewhere` in plain words (issue #43, 2026-11-01). Resuming catches up the same way, never a merge (`_catch_up_with_origin`);
  - layouts: native (`questions/<q>/` with `X.xml`, `X_fields.md`, `X_description.md`, `X_logs.md`; older flat questions use `.fields.md` / `.plan.md` / `.md`) or gitsync (flat `.xml` under `top/`, delete and rename refused).
- **Import-safe guards:**
  - `moodle_import_defaults.make_import_safe` on every write (and `mustverify=0` where `showvalidation=0`);
  - `bank_tools/stackcheck.py`;
  - the pre-commit hook `bank_tools/check_import_safe.py`, installed by `bank_hooks.py`;
  - `bank_tools/expand_for_moodle.py` to fix an old compact file.
- **No Moodle connection:** `moodle_export.py` writes into `moodle_exports/`.
- **STACK-API:** `stack-api/docker-compose.yml` (goemaxima + stackapi, STACK 4.13, port 3080; our build of stackapi keeps each question's compiled form between calls, `stack-api/Dockerfile`, 2026-11-02). The desktop app defaults to IDEMS's hosted server; Edinburgh is a third choice.
- **App layer:**
  - `app_service.py` (AgentRun, BankBrowser, saving hand edits). BankBrowser downloads a bank again when its copy is older than `FRESH_FOR` (60 s) and lists it afresh when that changed anything, so a colleague's work shows without the refresh button (issue #42, 2026-11-01);
  - `event_stream.py` (per-session events, `wait_for_news`), `progress_log.py`, `live_thinking.py`;
  - **`ui/`** (Streamlit, the developers' tool);
  - **`webapp/server/`** (FastAPI, 101 routes, 76 outside desktop mode; see `system_map.md`; `guard` / `foundations.may`; `run_host`, `conversations`, `plan_routes`, `editor`, `preview`, `requests_routes`, `settings`, `desktop`, `standin`);
  - **`webapp/web/`** (React + Vite; since 2026-10-30 every page comes from one page list, `shell/pages.json`, and each basic page draws its states and next steps from `next/<page>.json`. Pages: Questions (`BankPage`), Question, Editor, Plan, New question, Writing with the AI (`ConversationPage`), Your materials; In progress (`DraftsPage`), Issues (`RequestsPage`, `RequestPage`) and Batch; Moodle (`QuizzesPage`: the Moodle page and a quiz) and the quiz editor; Pipeline, Instructions (`AgentsPage`), Reference pages (`DocumentationPanel`), Rules; Settings, Setup, Design. See `system_map.md`);
  - **`desktop/`** (Electron 0.2.1: starts `python -m webapp.server.desktop`, data in `%APPDATA%\STACK Authoring`).
- **Logs** (`experiments/`, or `%APPDATA%\STACK Authoring\logs` in the desktop app):
  - `pipeline_usage_log.csv`, `pipeline_usage_journal.csv`, `usage_log.csv`, `api_check_log.csv`. Each journal row carries its sitting and, since 2026-10-22, its question run's `run_id` and `question` (`agents/run_context.py`, entered by `_run_one_question_session`, which keeps the id of a run already named: a batch's question); a journal with older columns is set aside as `pipeline_usage_journal_until_<date>.csv`; a call cut short by Stop has its row, "<agent> (stopped)" (session 5);
  - `batches/` (`BATCHES_DIR`): one JSON file per batch (session 5);
  - `progress_log.jsonl`, `ui_sessions/`;
  - `cassettes/`, `author_bench/`, `review_bench/`.
- **Developer tools:**
  - `affected_tests.py`, `full_suite_guard.py`;
  - `author_bench.py` (10 fixed plans; "right first time" 6/10 on 2026-10-22, about $1.30 a run), `review_bench.py`;
  - `agent_prompts.py`, `rotate_project_log.py`, `compare_stack_servers.py`, `stack_docs_reminder.py`, `answer_test_brief.py`, `stack_forbidden_names.py`;
  - `fetch_stack_ai_rules.py` (STACK's rules for AI authors at a pinned version, `--check` for a newer one), `sweep_prt_checks.py` (a PRT check over every bank, report only);
  - CI: `.github/workflows/tests.yml` (Windows, Python 3.14, every PR and push to master); `stack-ai-rules.yml` (Mondays: STACK's rules for AI authors changed since the pin? an issue on the mirror if so).
- **`reference/`:**
  - 64 cheat-sheets (plus README and MANIFEST), and STACK's own two files for AI authors on the same shelf (`AI_authors/`, copied unchanged at the pin in `docs/stack_upstream/PIN.json`, 2026-11-11, #49);
  - 170 on-demand pages mirroring STACK's `doc/en`;
  - 15 linear-algebra `.fields` examples and 6 on-demand `.xml`;
  - the Planner's reference source.

## Found while mapping (22/10/2026)

- `question_assembler.check_well_formed()` and `agents/reference_rules.py` are not on the build path. Checked 2026-10-22: the first is used by `textbook-stack/gen_items.py` (project 2); the second is a proposal kept on purpose, waiting on Michele's Retriever-cost decision (TODO). `verify_bank_layout()` is now called once per bank by `question_banks.resolve_bank`, refusing only a clear mislabel.
- `docs/architecture.html` (last updated 2 October) still says Grok is the default and a bank has three files per question. It is otherwise a fair picture of the design principles.
- **Unverified:**
  - whether the Author's parts state the 3-round limit;
  - the exact content of `ReferenceCache.preamble`;
  - whether the Author gets `can_ask=False`.
- **Not on the build path:**
  - `input_capture.py` (records input for replay);
  - `keyed_form.py` / `prt_form.py` (the hand editor's forms).
