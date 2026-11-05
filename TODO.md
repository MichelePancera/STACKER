# TODO

What's left to do, one line each. The story behind an item is in the log
entry it names (`PROJECT_LOG.md`, or `log/YYYY-MM.md` for earlier months;
the index at the bottom of `PROJECT_LOG.md` finds any date or title).

**House rules for this file:** delete an item when it's done, don't tick
it (the log is the record). Keep each item to a line or two, with a
pointer to the log for the detail. "Michele" marks a decision that is his
to make. "Co-design" marks wording an agent will read, which is written
together and not drafted solo.

The previous version of this file, with every story and every ticked item
up to 2026-10-02, is `archive/TODO_until_2026-10-02.md`. An older code
comment that cites a "TODO.md section" means that copy.

## Next, in this order (Michele, 2026-10-15)

1. **The pipeline's quality**: the reliability plan's measuring tools and benchmark, then the fixes they show (log 2026-10-03; then the "Speed of the agents", "Question fields and grading", "Pipeline code" and "Live tests" sections below).

These come before the UI work in the sections below.

**The objective behind all of it (Michele and an IDEMS colleague, 2026-10-22; issue #27, log of that night, plan §5.2):** everything in the app editable like the repo itself; the pipeline first, our STACK pipeline as the default. Build each new feature as a piece (type, editor, default, layers) and each new check as a block with a contract.
- [ ] **Michele and an IDEMS colleague:** may a person rewrite the interface itself on the hosted app, or only on the desktop app and through PRs?
- [ ] **Look at Michele's colleague's similar work** before designing the editable pipeline (who and where: Michele).

**The five-session plan in `docs/batch_work_plan.md` is built** (sessions 1–5, 2026-10-22: parallel safety, notes to the Author, the students, quizzes, the orchestrator).
- [ ] **Michele: review the students' DRAFT lines** (log 2026-10-23): only what is wrong; enough answers on more than one variant. Their effort stays low.
- [ ] **First live read of an image attached to a bank issue on GitHub** (log 2026-10-23, night): built from GitHub's documented behaviour, never tried on a real one; a cent or two.
- [ ] **Golden examples for the Author** (log 2026-10-23, evening): Michele picks 4–6 first-year questions, one per everyday type; the Retriever offers them by type.
- [ ] **Next live batch test:** check the fixes of 2026-10-23 (no git crash with two Add to bank at once; #163 closed when its page opens; braces gone; the Planner's reviews never cut short; how many answers the students now try, and their cost).
- [ ] **Michele: review the DRAFT lines of 2026-10-23 (evening):** the Planner's "Build it" lines, the orchestrator's press_build_it line; and a batch's category folder (the orchestrator now proposes one).
- [ ] **Michele: review the DRAFT prompts** of the batch work (the list is in that log entry).
- [ ] **The review's "Later" items** (R4 pause the batch, A9, C4, B6, B7 and the nits): on the review page https://claude.ai/artifact/9EhvBXyeX7DjEXz4yQ2CGp, each with its choice in the page's database.

**The next sessions, in order (updated 2026-10-22; first written 2026-10-20).** The items themselves are in the sections below.
- [ ] **A. Michele's quick calls:** report NumDecPlacesWrong upstream; keep the `contribl://` rule.
- [ ] **B. The review bench rerun (billed, ~$3), not yet (Michele, 2026-10-22):** the critic draft and both tweaks are in (log 2026-10-22, evening and late night); the rerun measures them and settles which model reviews (Grok or Sonnet).
- [ ] **C. The Author bench after the EXPECT change (billed, ~$2.6, Michele's go):** two runs on the same 10 plans, to see whether leaving EXPECT out gains the rounds the build's own test cases were meant to save.
- [ ] **D. The banks, via PRs with Michele's go:** the three Q2s with leaked answers; `vertical_ball_throw`'s model answers; `parametric_cartesian_line_3d`'s `subtract`; `floatp` in 18 questions; then how 127 compact PRTs got past the import-safe guards.
- [ ] **Michele: the 33 bank questions that lose marks without a hint** (Test bank 8, Linear Algebra 10, SRM 15): leave them to be fixed PRT by PRT on their next edit (what happens now), or a sweep? (log 2026-10-22, late night)
- [ ] **E. The reliability plan (item 1), what is left:** a benchmark of real requests chosen with Michele (the rendered-text scan and the wrong options/Parsons swap are built, 2026-10-22).

To fold in while reading the agents' definitions: lessons from an earlier STACK-agents project that Michele picked (log 2026-10-19, "What an earlier STACK-agents project teaches us"). Co-design for the prompt wording.
- [ ] **Maybe: a cheat-sheet of common student errors** with Maxima recipes (partial distribution, (a+b)^n → a^n+b^n, √(a+b) → √a+√b, a/(b+c) → a/b+a/c, index laws, the three power-rule integration errors, differentiated instead of integrating). Flagged 2026-07-06, never built.
- [ ] **The worked solution names the method or concept in words** before the algebra. Author, `4_writing_style.md`.
- [ ] **Doing nothing is a valid outcome; flags are precise:** don't invent changes; a concern names the question, the problem and a proposed action; the bar is "would a student or examiner be embarrassed?". Planner review (and the Author on edits).

Left from the live test and the scores fix (log 2026-10-20):
- [ ] **`DECIMALS(x, d)` in qtest inputs:** the assembler expands it to the CT recipe that types `7.50` (30/30 on the STACK-API, `99.995` → `100.00`); then a line in Numerical.md / Units.md. Not built yet. Since 2026-10-21 a plain `dispdp(x, d)` recipe works (the assembler no longer wraps it): check whether DECIMALS still adds anything (rounding like `99.995`).
- [ ] **Qtest recipes run with simplification off** (`expand(ta1)`, an `if`, a negative number like `rest(L, -1)`, where `-1` stays `-(1)`): a line in the Testing sheet and Form.md: compute the value in a question variable first.
- [ ] **127 bank PRTs are compact** (no scores in the XML: SRM 89, Test bank 38) although the bank should be import-safe (2026-08-26): find how they got past the guards, then expand them.

Left from the Parsons live test (log 2026-10-20, afternoon and evening):
- [ ] **Michele: fix the three merged Q2s in the Test bank?** Proposed: (a) asks for n²+2kn+k² with k random, so the blocks can say (n+1)² again; `induzione_dispari_sonnet` also loses its syntax hint (the new check refuses it as it is).
- [ ] **A resume loses a plan revision a crash left uncommitted** (written in the worktree, read from the branch). The afternoon's cause is fixed; recover only if it happens again.

Found 2026-10-21, checking the Author's errors against the docs:
- [ ] **18 bank questions call `floatp`, which Maxima doesn't have** (U16 ×17 in the MOOC bank, `diagonalisability_2x2`): the number block's line `if ratnump(nc_t) or floatp(nc_t)` is dead, the decimal takes the long path and works. Michele: remove `or floatp(nc_t)` there too (identical behaviour), via a PR per bank? Until then the new check names it on any edit of those questions.
- [ ] **Michele: keep the `contribl://` rule?** STACK's docs advise against it for live questions; ours came from a local Moodle that couldn't reach GitHub (2026-07). Instructions, code and sheets now all say `contribl://`.
- [ ] **`vertical_ball_throw` (Test bank): the model answers are not in the form their inputs ask for.** `ans3`'s has more than 2 decimals, so the input refuses the answer shown to students; on variant 2 `ans1`'s isn't 3 significant figures and scores 0. Found by the build's new model-answer check (2026-10-21); the Author's qtests used a rounded recipe, so nothing saw it. Michele: fix it?
- [ ] **The students, what's left** (built 2026-10-22, session 3): Michele reviews the draft prompts (`definitions/agents/breaker/1_job.md`, `student/1_job.md`, the students line in `planner/7_review.md`); the two review-bench runs, before (on a worktree at `661588f`, the review as it was: `--label pre-students-x3 --models grok-4.6,claude-sonnet-5-5 --repeat 3`, ~$4) and with the students (same, `--students`, ~$5), wait for his go; the Planner's default model (Grok, his call of 2026-10-20) follows from them.
- [ ] **`parametric_cartesian_line_3d` (Test bank) calls `subtract`, which Maxima doesn't have** (`setdifference` is): `extra_vars` stays unevaluated, so `is_valid_form` is never true. The model answer still scores 1 (checked on the engine); the wrong-answer branches' feedback needs checking. Michele: fix it?

Left from "any answer test" (issue #24, built 2026-10-19; log of that day):
- [ ] **Report upstream:** NumDecPlacesWrong marks a student `0` correct against any positive answer (`sa-ta < 10^-n` with no `abs`; checked on 4.13). Michele: open it on STACK's tracker?
- [ ] After a STACK update: `python tools/answer_test_brief.py --check-table`, then `--write-cases reference/stack-docs/on-demand/Authoring/Answer_Tests/Cases`.

Left from the split and the Agents page (issue #13, done 2026-10-15; log of that day, steps 1–9):
- [ ] A person's copies of parts or pages that no longer match a file after a re-split are silently unused: list them on the Agents page.
- [ ] An added cheat-sheet has no `covers` tags, so `agents/reference_rules.py` never suggests it (the live test: not picked). Let the Add a page form take a summary and tags.
- [ ] Desktop app: rebuild before sending (0.1.2 has the old single-file loader, fix PRs then stay in the issue).
- [ ] Only the person's own proposal for a bank's rules shows; a teammate's open one isn't listed.

## Priorities from Michele and two IDEMS colleagues (2026-10-06)

Set in a meeting on 2026-10-06; the reasons and the conflicts with earlier decisions are in the log (2026-10-06, "Priorities after the meeting with two IDEMS colleagues"). These come before the sections below.

**High**
- [ ] **The desktop app (Electron), first; the web-app build below is paused, the web app is still the goal** (Michele, 2026-10-08; log of that day). Plan and steps in `docs/desktop_plan.md`; steps 1 (IDEMS's STACK server against ours) and 2 (desktop mode in the server) done 2026-10-08; steps 3 (first run and Settings), 4 (packaging), 5 (the Electron shell, `desktop/`) and 6 (the installer, `python packaging/build_app.py`; signing how-to `docs/desktop_signing.md`) done 2026-10-08; next is step 7, testing in Windows Sandbox. Michele: ask the signing colleague whether they sign files sent to them (two rounds, as the how-to says) or can run a signing command in our build (one round, uninstaller included), and with which kind of certificate.
- [ ] **One AI provider is enough** (Michele, 2026-10-08; log of that day, step 3 mockup): a setup per provider (all Claude with an Anthropic key; all Grok with an xAI key), the reference picker on a small fast model (Claude Haiku 4.5; setups and `grok-4.20-0309-non-reasoning` added 2026-10-08; still to do: one real run checking the reference picker picks well on it (billed: ask Michele). Michele's answers: Windows only, for people who already use git, the colleague signs several files whenever needed.
- [ ] **Desktop app: Display (theme), Language and the "seen" notes are forgotten at every launch.** The pages keep them in localStorage, which belongs to the address with its port, and the port is new each launch (checked 2026-10-08: what one launch stored, the next didn't see). Keep them with the other settings on the server (Settings already has a store), or give the window one address that doesn't change (a custom scheme in the shell). The web app is not affected (log 2026-10-08, step 5).
- [ ] **Desktop app: "Downloaded question.xml" shows before Save As is answered,** so Cancel still reads as downloaded (`webapp/web/src/api.ts` download(); the shell's Save As comes after the click). Fix: a `saveFile` in the DesktopBridge that answers the chosen path or null (log 2026-10-08, step 5).
- [ ] **Desktop step 3: the "key missing" and "key refused" messages still say to edit "your .env file"** (`agents/run_status.py` describe_crash, `agents/api_keys.py` missing_key_message), which desktop mode ignores. Say where the keys really live (Settings) once step 3 moves them (log 2026-10-08, step 2 review).
- [ ] **Desktop Settings: a mistyped xAI key may read "couldn't reach xAI" instead of "refused"** (`webapp/server/settings.py` check_key counts only 401/403 as refused; xAI may answer 400). Check what xAI really answers to a wrong key (one free request, but ask Michele) and treat it as refused (log 2026-10-08, step 3 review).
- [ ] **The preview sends questions without an explicit `<specificfeedback>`:** IDEMS's STACK server then grades with the raw text `[[feedback:prt1]]` (log 2026-10-08, desktop step 1). Apply `explicit_specificfeedback` in `prepared_preview_xml`, with its test.
- [ ] **`/test` over 60 s on IDEMS's STACK server:** split into groups since 2026-10-08; U4.10 (240 checks) still fails there after 135 s. Rare (Michele); wait for IDEMS's answer on the 60-s limit (log 2026-10-08, step 3 part 1).
- [ ] **Trieste LA bank: 17 of 23 files in the local clone have no `<specificfeedback>`** (not import-safe; the clone's last commit is 2026-08-29). Pull and check `main` first (log 2026-10-08, desktop step 1).
- [ ] **Michele: tell IDEMS about the desktop app and IDEMS's STACK server** (the list in `docs/desktop_plan.md`, "To tell IDEMS", step 1's findings included).
- [ ] **The build (paused 2026-10-08 for the desktop app):** phase 0 done 2026-10-07 (part 1: pure logic out of `ui/`, two bugs; part 2: the server in `webapp/server/` with the four foundations and API tests), its Streamlit click-through still to do (plan §6). Phase 1 steps 1-3 done 2026-10-07 (the design system, browse, preview; edit by hand, check, save, add, download; the agents: New question's two roads, plan, build, review with marks to confirm, Stop: log of that day). Next in the first slice: mixing (Ask the AI author from the editor, edit by hand while the Planner waits, the chat panel in the editor); the brief is `docs/webapp_plan.md` §0, run as its "How to run the build" says (ultracode only for a big review; desktop-width browser tests). First Michele's comments on the reviewed mockup (aligned and reviewed 2026-10-07) and the review's decisions (cleanup section below). His Moodle STACK form screenshot still wanted, to check the editor's order against his site (it follows the page he saved on 2026-09-29).
- [ ] **The case study, with the new interface and the PreTeXt examples.** Extend the 2026-10-01 draft for stack-assessment.org (Claude Doc https://claude.ai/code/artifact/d7627b96-86a8-4cd8-b18d-749ea41931f3) with the web-app mockup and the textbook examples: SRM-Textbook (11 questions embedded and live: 10 quick reviews and one in Chapter 2's text, PRs #30–#40) and the Ghana book. Michele: show the mockup as "where it's going" next to what works today (rec), or wait for a working web app (phases 0–1, many weeks)? Michele: who it is for and where it is published.
- [ ] **Michele: hosting, the talk with IDEMS (2026-10-07).** Plan §8.1's seven questions, plus the ones today added: one shared service or one copy per institution; login with an institution's own accounts (Microsoft/Google), since school teachers rarely have GitHub (reopens decision 21); who owns the GitHub App and the domain; what it costs IDEMS per month. Then: switch `STACK_API_URL` to IDEMS's STACK server once its version and capacity are confirmed. (log 2026-10-04, 2026-10-06)
- [ ] **Michele: shape the PreTeXt draft screens in the mockup** (`#book-link`, `#book`, `#book-embed`, New question "From the book"; built 2026-10-07 from SRM-Textbook's real data by `tools/extract_book.py`, every screen flagged as a draft). Its open choices are the review's D6–D10 and F90/F98 (cleanup section below).

**Later (thinking now, building after the web app)**
- [ ] **Michele and an IDEMS colleague: the business model.** Institutions (schools, universities) as the customers; the code open, IDEMS selling hosting and support (the Moodle model: free to run yourself, partners host for a fee). Reopens plan §9 (a per-author fee plus per-token credit, decision 25) and the "billing per workspace" default that was waiting on it. [ACCOUNTANT] [LAWYER]
- [ ] **Michele: grants**, to develop and spread the system, part of the money covering institutions' AI cost so the API price meets a subscription's. Note: consumer subscriptions (Claude Pro, ChatGPT Plus, ...) may not be used to power a service for others, so the subsidy pays API tokens. Ways to lower that bill first: cheaper models (Grok 4.6 measured at $0.575 a question), prompt caching, providers' batch discounts for non-interactive work, providers' education or non-profit credit programmes (to look up).
- [ ] **Michele: teamwork and roles.** Reopens decision 39 ("no teams feature of our own"). Options: mirror GitHub's repo roles (read, triage, write, maintain, admin) and org teams, which needs no code of ours but every teacher on GitHub; or our own roles per institution and bank (author, reviewer, editor, admin), needed anyway if institutions log in without GitHub.

**Low**
- [ ] **The orchestrator, what's left** (a request run as a batch, built 2026-10-22, session 5; issue #15): Michele reviews the DRAFT prompts (`definitions/agents/orchestrator/1_job.md`, `2_how_this_app_works.md`, the new line in `concierge/1_job.md`, the tools' descriptions, and the cross-check's line in `orchestrator/1_job.md` with `read_reviews`'s description, log 2026-10-22 "the orchestrator's cross-check") and the batch page's screenshot; then a live (billed) test of a small batch, his go. Not built: adding a question to a started batch; picking up drafts reserved on the request itself; telling the orchestrator when a plan is ready (its final reviews it is told, since the cross-check); the cross-check's own checks in code (same notation, none too alike: the agent judges them today); the "quick change" route for one change to many questions (one draft, mechanical changes by code); a browser test of the batch page. (log 2026-10-22, session 5)
- [ ] **Quizzes, left from session 4** (log "2026-10-22 (session 4)"; `agents/quiz.py`): Michele to review the DRAFT quiz tool descriptions in `agents/concierge.py`; the editing screen; a check on a real Moodle (#25) and of gitsync's `importquiztomoodle` on a folder of bank questions only; random picks by tag, quiz password/Safe Exam Browser/completion, Moodle 4.2+ question numbers and 4.4+ grade items are not carried; `show_page` can't open a quiz page.

## The web app's server: left from the tech plan's phase 0 list (log 2026-10-07, part 2)

- [ ] **Michele: prompt lines the New question route needs** (log 2026-10-07, phase 1 step 3). The Planner's opening for a new question (`NEW_QUESTION_CONTEXT_TEMPLATE`) says the question was "agreed with the user in an earlier conversation with a different assistant" and asks what it should do; on the direct route the person's description follows as their first message. An opening that carries the description would be true and save one billed Planner turn. To write together.
- [ ] Left from phase 1 step 3 (log 2026-10-07): languages, idnumber, tags, a copy of a question and attachments on New question; the plan card shows only once the plan is locked in (the Planner's draft plan is prose; Build it sits by the reply box); the activity line's "build round 1 of 3" counts the Author's attempts (agents/run_status.py); the blank form's "doesn't build" says TANS; a web sitting writes no summary row to the usage log (each call is in the journal); a recording run doesn't capture thinking text (agents/backend.py would have to keep it on the response); polish of the chat panel (heights, the pinned review at small sizes, the yes/no prompt's text).

Not in Michele's trimmed phase 0; each when a screen needs it.
- [ ] Routes for settings and the models catalogue; settings writes inside `use_session` (tech plan §2.2 item 8). (The STACK preview routes are done, log 2026-10-07, phase 1 step 1.)
- [ ] The preview, still to come (tech plan §8.1-8.3, the phase 1 "Preview panel" row): `/download`, GeoGebra questions (they load code from geogebra.org, which the widget's policy refuses), STACK's own `styles.css`, a real mouse drag on a JSXGraph point checked by the browser test (2026-10-13: Playwright's drag didn't reach the widget; Fill in did), the separate preview origin with a short-lived token (before hosting), and the limits on calls in flight. MathJax 2.7.9 has a ReDoS advisory fixed only in v4, which STACK's scripts can't use: it runs inside the sandboxed preview only.
- [ ] **Michele: the editor's read-only fields** (name, ID number, default mark, specific feedback, description, options, tags, deployed variants; penalty is editable since 2026-10-09; log 2026-10-07, phase 1 step 2). Making them editable means widening the fields view every agent reads (rec; the new lines written with Michele) or a second, XML-shaped write path (not rec: its own data-loss risks).
- [ ] **Michele: one Add to bank = one version?** Today each save of a draft becomes a bank version when it is merged (the dialog counts them). Squash-merging would give one version per Add, closer to Moodle; the drafts' history would then live only in the merged pull request.
- [ ] The editor, still to come: a new question written from a blank form (+ New question), Ask the AI author (mixing), Redo, the language switch, the editor's layouts and pop-out windows, the edit-conflict dialogs for a colleague's newer version, "Add a test: the model answer gets full marks". Two races fixed without a test (log 2026-10-07, step 2: a stale build's new sections, an Undo during a form change).
- [ ] Small things from the review of 2026-10-07 (log of that day): the DOCTYPE check refuses a question whose CDATA quotes `<!DOCTYPE html>` (let expat ≥ 2.7.2 judge instead); the plot cache has no limit in bytes, nor a plot's size; `tests/test_webapp_preview.py` changes globals (anthropic, bank config, log paths) without `monkeypatch`; a `?v=` naming no version silently shows the current one; the list's version count (one `git log` over the bank) and the question page's (per file) can differ where merges are involved.
- [ ] The crash's technical details for the browser, once a scrubber takes keys and server paths out of the text and traceback (§2.2 item 2, §5.5); `repr=False` on `Session.api_key`.
- [ ] Non-daemon run threads with a SIGTERM handler recording `interrupted` (§2.2 item 7); a JSON result instead of `SessionLoopResult` (item 3).
- [ ] Before hosting: guard or turn off FastAPI's `/api/docs` and `/api/openapi.json` (open without the permission check today).

## Next: the cleanup review (2026-10-01)

Decisions are recorded on Michele's review page
(https://claude.ai/artifact/RXenRRzcGCrj1PyE9CFGjz, visible to him only).
Done: sessions 1–3 (A, B, C), E1–E4, F2, D1–D5, F1 for `ui/app.py`, the web-app plan (session 7, part 1: `docs/webapp_plan.md`) and its clickable mockup (part 2: `docs/webapp/mockup/`, https://claude.ai/artifact/WH1Au2LexmitFz57g9um3z).

- [ ] **Michele (optional): read the new Author and Planner prompts end to end** (`agents/author.py`, `agents/planner.py`; 2.5k and 2.9k tokens). Two independent audits mapped every old instruction to its new line (log 2026-10-02, session 3); the measurement is the A/B in `docs/live_test_checklist.md`.
- [ ] **Michele: the mockup review's decisions** (log 2026-10-07, "The mockup aligned and reviewed"; Claude's rec in brackets). D2 the "Ideas" chips under New question's description (remove); D5 the run pill's pulse (stop after a few cycles); D6 plain words for a pull request on someone's book, and the double meaning of "link"; D7 the book's 11 questions can't be opened or brought into the bank (a "Bring into the bank" button, the bank stays the one place to edit); D8 PreTeXt-author extras in v1 (public files note, the book's STACK server check, the published page after merge); D9 a question beside an exercise with different numbers; D10 the "no exercises to attach to" state. Moved to him by the verifiers: F31 the review's 4 question tests are not the draft's; F43 Check with STACK skips the Moodle tag check Download makes; F77 "how it's marked" vs the tree's name outside the editor; F90 a question from the book starts in a shape the book's checks reject; F98 four flags push the book's exercise list below the fold.
- [ ] Mockup leftovers, small (final check 2026-10-07): no multi-node tree with node descriptions is shown, so wrapped captions are unproven on a real tree; an edited answer note gives no warning when it stops matching a question test; empty/error states still missing for Materials (no results) and Settings → Banks and Assistants; the dev UI's `tree_dot()` (`ui/prt_editor.py`) doesn't draw a score set in the middle of a branch, which the mockup now does.
- [ ] **Michele: open mockup decisions** (plan §10.2b, log 2026-10-05): more of his notes are coming. (Decision 41 and where materials live were settled and built on 2026-10-12: log of that day.)
- [ ] **Co-design: the materials wording agents read** (log 2026-10-12): the descriptions of `read_material` and `search_materials` and the `[Material ...]` line, drafts marked DRAFT in `agents/materials.py`. Before the live-test round.
- [ ] **Images and materials, still to show for real** (log 2026-10-12): a real image read by Sonnet 5 and by Grok 4.6 (billed); a shared material on a real GitHub bank; a gitsync bank with a `materials/` folder against gitsync's own CLI. Not built: scanned PDFs read page by page as images; either feature in the Streamlit dev UI.
- [ ] **Once the web UI is finished: the Concierge learns it** (plan decision 43, decided): "show the user X" tools that only move the page (a question, the editor at a section, a filtered list, a request, a draft); and a short note on the interface in its prompt, only the essentials, written with Michele. Not before the UI is finished. (log 2026-10-05)
- [ ] **The Concierge's tidy-up advice in the pipeline** (plan decision 44, decided 2026-10-05, mocked up): a read-only "bank check" tool on `read_all_question_files()` (one line per question + the facts: same titles, shared/missing idnumbers, two idnumber patterns, code-only titles, state-named or duplicate categories, untagged); `survey_bank` gives paths only today; the prompt line written with Michele. (log 2026-10-05, third notes)
- [ ] **The quick change in the pipeline** (decided 2026-10-05, mocked up): a Planner route that skips the plan and the build loop for a small request, the AI author's targeted edits (`agents/edit_apply.py`), a STACK check, keep or undo; the prompt line written with Michele. Phase 0 or earlier, his call. (log 2026-10-05)
- [ ] **Michele: four mockup questions** (log 2026-10-04, part 2, "Open"): the road bar for questions written by hand; the product name; a screenshot of his Moodle STACK edit form (section order, input labels); whether to fix `quadratic_factoring.xml` (AlgEquiv accepts the unfactorised form) and U09.08 (`e1`–`e3` undefined in the worked solution and note).
- [ ] **Re-price the Sonnet 5 rows logged at $3/$15** (cost × ⅔, rows from 2026-09-03 10:01 to 2026-10-14; not done as of 2026-10-22, all 104 rows unchanged; the backup `experiments/pipeline_usage_journal.csv.bak-before-sonnet5-reprice` is for this) in the local logs: `experiments/pipeline_usage_journal.csv` (set aside as `pipeline_usage_journal_until_<date>.csv` at its first new row since 2026-10-22), `experiments/pipeline_usage_log.csv`, and the desktop app's `%APPDATA%/STACK Authoring/logs/pipeline_usage_journal.csv`, backups first. Approved by Michele 2026-10-14; the run was held by Claude Code's permission check (the desktop journal has no such rows) (log 2026-10-14, "Sonnet 5 back to $2/$10")
- [ ] **At the next live-test round (billed, ~$0.05-0.10):** save "worked solution in Italian" in one session, then have the Author build a question in a new session; does it obey? (log 2026-10-14, "Remembered rules reach the agents' next turn")
- [ ] **Michele: paste the xAI console's spend for 1–2 Oct** so Claude can check whether Grok's reasoning tokens are in the logged cost (plan decision 6). (log 2026-10-03)
- [ ] Found by reading during session 7, not reproduced; each fix with its regression test. Phase 0 part 1 fixed the queued reply and the hand-edit save path (2026-10-07); the rest: two worktree races (wait for hosting, plan §0) (`agents/question_bank.py:1006-1009, 1036` and `:1338-1385`); sidebar setting changes logged to the default session; no Stop while the chat panel is hidden. (log 2026-10-03, 2026-10-07)
- [ ] **Dev UI: "Save & tell/start Planner" that needs a choice shows nothing until the next click** (the "Save here" question is drawn above those buttons). Found in session 6, left as it was. Fix: rerun the editor panel when a save is left pending. (log 2026-10-02, session 6)
- [ ] **Dev UI: "Save & start Planner" with the chat hidden opens the Planner only once the chat is shown** (the chat panel hands the request over). Fix: hand it over from the watcher, or open the chat with the start. (log 2026-10-02, session 6)
- [ ] **Michele: open the page with the chat (and preview) on?** D3's first fix, skipped because it reverses his 2026-09-30 call that all three panels start off. One line in `_render_panel_toggles` either way.
- [ ] **F1:** split the other four biggest files (`question_bank.py`, `planned_authoring.py`, `planner.py`, `backend.py`), each when we're working in it anyway. `ui/app.py` is done (log 2026-10-02, session 6).
- [ ] **Michele: the Retriever is 23% of a run's cost** (trigger fired). Options: `agents/reference_rules.py` as a deterministic pre-filter; a sheet-list-only prompt (needs a live A/B); or the 5-minute cache tier for the Retriever alone. (log 2026-10-01, session 2)
- [ ] Later: A2 (shrink git history: force-push, everyone re-clones), D11 (the remaining single-user assumptions, including adding/removing banks from the UI).

## Speed of the agents (Michele, 2026-10-05: "we cannot have a service that takes 13 minutes")

Where the 13 min went, and why these levers: plan §5 "How long the agents take", log 2026-10-05 (fourth entry). In the order of our priorities: no bugs, quality, then speed.

- [ ] **Fewer failed rounds** (the biggest lever, and it helps quality): a pre-check for known Maxima mistakes (e.g. `rand_with_prohib`'s arguments) before the STACK call; keep turning recurring Author format mistakes into code that catches or accepts them; make the Planner's review decision structural (a button in the web app, or force the tool call when its text claims a decision).
- [ ] **Fix rounds as targeted edits, not full rewrites** (usually ~5 s against 25-40 s; one edit took 83 s when the Author went reading).
- [ ] **git/GitHub off the waiting path:** commit locally at once and push in the background (keep the local commit for crash safety, `agents/planned_authoring.py`), fetch the issue context once per session, create issue/branch/draft PR in the background. Estimated 30-50 s per run; measure first (next item).
- [ ] **Measure it properly:** per-tool timing in `progress_log`; and in `docs/live_test_checklist.md` "Record for every run": the sitting's wall-clock, the simulated user's time and the service's time, separately. The PR #103 run log is kept in `live_test_turns_archive/` (the live test wipes `live_test_turns/`).
- [ ] Round of 2026-10-12, wording with Michele: Planner reasons away defects it noticed; Concierge's extra confirmation; image reader gives no grid coordinates; reference picker drops Graphics/Conditional_blocks sheets. (log 2026-10-13; the language and the merge claim are done)
- [ ] Fix the four merged Test-bank questions: diagonalisability_2x2 (`[[elseif]]`, loop fall-through gives a wrong model answer on seeds 83/106), lines_complanar_or_skew (`<validator>` element → `OPTIONS:`, "∅" in the general feedback, "complanar"), simple_pendulum_period (trailing zero lost: teacher answer as a string); dot_product_orthogonality is below. (log 2026-10-13)
- [ ] Delete the 2026-10-12 round's orphan stub branches (one on GitHub) and merged PR heads, with Michele's go. (log 2026-10-13)
- [ ] Attachments reach a NEW issue only: on USE_EXISTING, add them as a comment? (log 2026-10-13)
- [ ] **Michele: only with a billed comparison** (his go): lower the Planner's effort or change its model. Its two slowest calls (plan 97 s, review 76 s) are its judgement.

## Question fields and grading

- [ ] **Co-design: `SPECIFIC FEEDBACK` and an `OPTIONS` section in the fields view** (question-level settings, the three standard PRT messages, hints; penalty is done, (log 2026-10-09)), plus a one-line Author prompt note. The PRT half is done. (log 2026-09-17, 2026-09-29)
- [ ] **Michele: legacy PRT names (`prt1`, `prt2`).** Since 2026-10-02 the scope check accepts any PRT that uses the input, so a legacy `prt1` grading `ans1` passes; the Author's prompt still asks for `prt_<input>`, so it may still rename. Keep legacy names on edits, or rename as a deliberate first step? (log 2026-09-17, 2026-10-02 phantom prt1)
- [ ] **Co-design: TESTOPTIONS.** Form tests (`CompletedSquare`, `FacForm`, ...) need node test options, which the fields format rejects. Either the format grows a key, or the grading sheet gets a verified syntactic-form recipe. Decide before the next form-check question. (log 2026-08-10, ninth live-test)
- [ ] **Co-design: qtest reshape step 2**, observation-native cases (EXPECT optional, the Author names values only). (log 2026-08-13)
- [ ] The Planner suggests qtests for values the input rejects; the prompt rule only works at review time. Check it in code, or accept it as review-only. Possibly moot since qtests became cheap probes. (log 2026-08-01, later; 2026-08-11)
- [ ] Adding an input restriction (e.g. `2dp`) can make existing qtest values Invalid. Probably mooted by the qtest severity split; confirm on a live sitting, then delete. (log 2026-08-01, later)
- [ ] Explore deployed variants (STACK's variant mechanism). Not scoped.

## Pipeline code

- [ ] **Small steps: the first measurement (billed, Michele's go).** `python tools/author_bench.py --pipeline small_steps --dry-run` first (free, needs the local STACK-API and the bench's bank), then `--label first` against ours' last run, then the ladder (`--models`, `--step-models`). Then the threshold for a step's floor. (log 2026-11-02, later still)
- [ ] **Small steps: a bench per step** with golden inputs from the merged questions, so a step's failure is its own (`docs/small_steps_pipeline.md` §4).
- [ ] **Small steps, next: the Planner, the review and the Guide**, thought over the same way once the build is measured (Michele, 2026-11-02).
- [ ] **Pipelines on a screen:** choose the one in use (today `PIPELINE` in settings.env), and later make one; the arrows move from agent.json into the pipeline files when the page edits them (issue #27).
- [ ] **Small steps: a note sent during a build** reaches the AI author only; send it to the Maxima and text authors too (`agents/agent_notes.py`).
- [ ] A stream that stalls (no chunk for 20+ minutes) only fails when the connection finally drops. A read timeout would end it sooner, but must not cut a long reasoning call: measure first. (log 2026-10-09)
- [ ] **Michele: replay `reasoning_content` in the OpenAI-compatible tool loop?** For continuity, not savings; DeepSeek requires it with tools, and xAI calls leaving it out a top cause of cache misses. (log 2026-09-03, Grok caching)
- [ ] **Michele: companion `.md` files land inside `top/` on a gitsync bank.** Leave them, or use a sibling folder? (log 2026-09-15)
- [ ] The Concierge once passed a folder as `relative_path`, then misdiagnosed the failure as a missing file. It degraded gracefully. (log 2026-08-01, later)
- [ ] The per-question metadata log: shorter, nicer to read; and should it live inside the question folder at all?

## Dev UI and preview

- [ ] Preview vs Moodle: vendor STACK's `styles.css` into `ui/preview_assets/`. Cause verified: matrix inputs inside a set stack vertically with no brackets. Other differences still to collect from Michele (shown language on a multilang question, theme, MathJax, STACK version). (log 2026-09-09)
- [ ] `algebra/exponential_equation_logarithms` (Test bank) fails `/render` intermittently on an `s_assert`, although the same seed renders from Python. Maxima state between requests is the suspect. (log 2026-09-30)
- [ ] **PRT node descriptions:** the Author's prompt requires them (checked 2026-10-22). Still open: the hand editor could warn on an empty one (the mockup shows a warning, review D3); Michele: sweep the banks' existing questions, or let each fill in on its first edit (what happens now)?
- [ ] Colour the variables in QUESTIONVARIABLES/QUESTIONTEXT: one colour per variable, red if used but undefined, faded if unused. Moot if D6 brings a real code editor. (log 2026-09-29)
- [ ] **Co-design: start the Author directly on a question from the browser.** Is the starting point a written request or the edits just made? (log 2026-09-09)

## Questions and banks

- [ ] **MOOC U16: re-import the 28 reviewed questions into Moodle** (bank pushed 2026-10-06; Moodle still has the 2026-09-25 versions). (log 2026-10-06, MOOC review)
- [ ] MOOC U16, three exotic inputs still mis-graded: U16.40 a component written with `lg()`/`root()` (opposite-direction test), U16.66 a correct pair scaled by ~10^200, U16.54 a huge integer under a root times out. (log 2026-10-06, MOOC review)
- [ ] Other banks with typed numbers graded by a property (Linear Algebra, Ghana, SRM): the same `inf`/disguised-zero holes are likely; sweep with `bank_tools/numcheck/`. (log 2026-10-06, MOOC review)
- [ ] Linear Algebra bank: older questions still give 0.5 for follow-through instead of full marks (rule from 2026-08-17). Penalty is no longer a rule (log 2026-10-09).
- [ ] **Michele: explicit `<specificfeedback>` in the banks.** Every write gets one since 2026-10-02; older bank files without one import into Moodle with a dangling `[[feedback:prt1]]`. Sweep them with `expand_for_moodle.py`, and make the pre-commit hook require it? (log 2026-10-02, phantom prt1)
- [ ] **Michele: close stray PR #80** in `test-stack-questions` (a duplicate of #81). From 2026-10-09: close issues #104 and #105 (their PRs closed old issues), and PR #112 with its branch and worktree (a crashed first attempt). (log 2026-10-09)
- [ ] Test bank `linear-algebra/inverse_2x2_with_det` (PR #108): QTEST 4's "wrong" determinant 2·det+1 equals det when det = -1, so it fails on those seeds; QTEST 6 duplicates QTEST 1. (log 2026-10-09)
- [ ] Test bank `algebra/quadratic_graph_roots_vertex_mcq`: QTESTs 5 and 6 fail on 5 of 10 seeds (before the 2026-10-09 edit too). (log 2026-10-09)
- [ ] Test bank `linear-algebra/dot_product_orthogonality` (PR #103, merged 2026-10-02): QTEST 2 expects `prt_ans2-2-T`, which is only the last node on orthogonal draws, so it fails on other seeds; and a non-orthogonal `v` can get an entry of 6. (log 2026-10-02, session 3)
- [ ] Resume PR #81 (completing the square). The fix list is in its review conversation. (log 2026-08-10, ninth live-test)
- [ ] Resume or abandon PR #83 (binomial). The Planner's diagnosis is on the branch. (log 2026-09-03)
- [ ] Ghana `a1_2_read_venn`: resume (billed). It is also the live check that 64,000 output tokens is enough. (log 2026-09-01)
- [ ] Ghana `a11_list_sets`: the verified set-comparison fix was handed to its review conversation, never written to the branch. (log 2026-09-02)
- [ ] Look at PR #87's and #89's plot sets in a real preview (#87 may have the autoscale flaw). B2: the shifted-roots distractor can share an x-intercept when |r1−r2| = 1. (log 2026-09-03)
- [ ] Look at the JSXGraph Venn example once in a browser (`reference/examples/on-demand/venn_diagram_randomised_jsxgraph.xml`). (log 2026-08-26)
- [ ] Re-check the two 2026-07-28 Moodle-import fixes (`mustverify` with `showvalidation=0`; an explicit 0-score branch) on a real import. (log 2026-07-28)
- [ ] A real test against a gitsync-managed bank: read access to the IDEMS bank (a colleague), or a throwaway one. (log 2026-09-15)

## Live tests

What to run and check at the end of the cleanup, and everything only a real
sitting can show: `docs/live_test_checklist.md`.

## Testing harness

- [ ] **Michele: keep the parallel live-test driver?** 2026-10-09 used a small helper (start a run in its own turn folder, wait for its turn, reply, show combined spend), now only in that session's scratchpad. Worth a place in `tools/` and a line in the live-test skill. (log 2026-10-09)
- [ ] **Michele's ok: write the two live-test harness fixes into `.claude/commands/live-test.md`.** The awaiting marker printed on its own line and matched unanchored; `next_input.txt` written via a temp file + atomic rename. (log 2026-09-03)
- [ ] Cassettes as regression fixtures; a sandboxed full-pipeline `--replay`; single-agent probes. Lower value since the agents switched to tool calls, so pick it up only with a reason. (log 2026-07-21)

## Deferred: revisit only with a concrete reason

- Real git↔Moodle sync. CLAUDE.md's no-Moodle-calls constraint stands until Michele picks a trade-off. gitsync (PR #2) is the versioned route, untested on a real gitsync bank. (log 2026-08-24, 2026-09-15)
- A deterministic multilingual path (one translate call + assembler + one validation). Which fields are in scope and what syntax each needs is undesigned. (log 2026-08-10)
- Fetching STACK docs live instead of the 2026-07-03 mirror; an on-demand Matz (1982) buggy-rules file; chunking the 835 KB Maxima library file; where an Enricher would fit.
- Models looked at and not pursued: grok-4.1-fast as Retriever, grok-4.3, grok-build-0.1, grok-4.20-multi-agent. (log 2026-09-03)
- Minor: a mangled em-dash in raw STACK-API text (Windows codec). The Linear Algebra bank's longest path is 148 characters against the 156-character worktree budget, so it fits, but tightly.
