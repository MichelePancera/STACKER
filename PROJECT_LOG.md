# Project log

This file is a plain-language record of what we decided, what we built, and *why*, for Michele to review at any time without needing to read code or git history. Newest first: a new entry goes at the top, directly below the "New entries go below" line.

- **What's left to do** lives in `TODO.md`. This log is the record of why.
- **Earlier months** live in `log/YYYY-MM.md`. Every entry's heading is listed in the index at the bottom of this file, so when a code comment says "see PROJECT_LOG.md, <date or title>", search this file for it and open the month the index names.
- **At the start of a new month**, run `python tools/rotate_project_log.py`. It moves last month's entries into `log/` and rebuilds the index.

**Added 2026-07-08**: when a decision had real alternatives on the table, log those too, not just the option that was picked — skip this only when there genuinely was just one sensible approach.

## Standing principles

### Standing principle (established 2026-07-02)

Michele wants this system to be **as general and model-agnostic as possible**. Whenever a decision risks compromising that — e.g. relying on a feature or convenience that only works with one provider — that must be flagged to him explicitly, with the trade-off, before proceeding. Not a one-off preference: this governs every future decision in this log.

### Standing principle #2 (established 2026-07-03)

The orchestration layer (which agent runs after which, how state flows between agents, where human-approval gates sit) must stay in its own clearly bounded module, separate from individual agents, the model backend, and the UI. *Why: Michele's team (IDEMS) is likely to move toward a dedicated orchestration tool (e.g. LangGraph) at some point — this project hand-rolls orchestration for now (see the "why not LangGraph" entry, 2026-07-02, in `log/2026-07.md`), but that choice needs to be swappable later without touching the rest of the codebase, not load-bearing everywhere.* Distinct from a single agent's own internal tool-use loop (e.g. fetching an on-demand doc mid-task), which lives in the model backend and isn't what an orchestration tool would replace. Documented in `README.md` under "Design principles."

---

<!-- New entries go below this line, newest first. -->

## 2026-11-09 — The Moodle tab goes: its download moves to Questions, its setup stays in Settings

**Why.** Michele: "the moodle tab should be taken away. the functionality to push pull should be in 'questions' and the setup in settings." A place in the top bar for one button (Download for Moodle by category) and a list of quizzes cost a click and a name; getting questions out is something you do *to* your questions.

**What changed.**
- The top bar has three places of your work: Questions, In progress, Issues (`shell/pages.json`; the Moodle place and its "Book" destination name are gone).
- Questions' head has **Quizzes** and **Download for Moodle**, a menu: All questions, then each category with its count, then Open your import page ↗ / Set your import page; on a gitsync bank it says a download is for another course (`moodle/BankDownloadMenu.tsx`; `useMoodleDownload` split out of `MoodleDownload.tsx` so a menu can start it).
- The Moodle page became **Quizzes** (page id `moodle` → `quizzes`, under Questions; `next/quizzes.json`, New quiz filled; new verb `new_quiz`). Quiz, quiz editor and New quiz sit under Questions too.
- Settings › Moodle already held the import page; its "where this link is used" now points to Questions.
- The assistants' page words, the help (`pages/moodle.md` → `pages/quizzes.md`, its old screenshot removed), the page-registry, show-page and settings tests, and the browser test follow.

**"Pull."** There is nothing to pull: the app never connects to Moodle (CLAUDE.md), and a gitsync bank syncs both ways with gitsync's own tool. If "pull" meant something else, it is a new feature to design.

**Other options.** Keep the Moodle page as a Questions sub-page with its card (one more page for one menu); put the category picker as a select + button in the head (the old card's shape, too wide for a page head). Renaming the page id rather than relabelling: an id `moodle` labelled "Quizzes" would mislead whoever reads the code next.

## 2026-11-09 — Two live tests of one question, and two fixes: the Planner hears the request, and marks need a test

**Why.** Michele asked for a quick live test of a medium question (the area between a parabola and a line, two parts with follow-through), then the same with a different mix of models. Both runs were billed: run 1 had the Planner on Sonnet 5.5 and every other agent on Haiku 5.5, with the Author switched to Sonnet mid-run at his word ($0.48). Run 2 had the Planner and Author on Sonnet, the rest on Haiku ($0.50). Both merged in two rounds: `calculus/area_between_parabola_line` and `calculus/area_parabola_line_sonnet` in the Test bank. He then asked for fixes 2 and 3 below.

**What the runs showed.**
- **The Planner never got the request (2 of 2 runs).** It opened with "from the name, I'm guessing…" and asked again about the two parts the person had already described. The cause was in the code, not the prompt: `start_new_question` puts the person's words on `ParsedConciergeDecision.request`, and nothing read them.
- **Both first drafts had a follow-through bug on a route that gives marks.** In run 1, "right for the student's own points" integrated line − parabola without `abs`, so with wrong points −20/3 got 1 and 20/3 got 0.5. No test case reached that route. The review listed it as unreached and the build passed. The Planner found it by trying answers by hand. In run 2, the route used the formula (s₂−s₁)³/6, true only where the curves really meet, so a student integrating honestly got 0. A test case reached that route, but its expected value came from the same formula. The Planner called the draft sound, and the person found the bug.
- **The Sonnet Author passed STACK first time in every round.** The Haiku Author needed a second round in run 1, and fixed a double minus by building the factors as strings.
- **The Breaker and Student on Haiku 5.5 (medium) added nothing:** 10 findings over both runs, none a defect. The Breaker stopped early "with time limited", as the Sonnet/Haiku pair did at low effort before 2026-10-23.
- **Run 1 merged a question whose own test 9 fails** on most variants. The test was "negated roots score 0", but when p = −q the negated set is the right one. Adopting one variant's outcome made it wrong on the others. The add guard refused it, and the Planner retried with `add_anyway` without saying why it had been refused. The question is still in the bank, failing.

**Fixed.**
- **The request reaches the Planner.** `run_planning_session(request=…)`, from `planned_authoring`, adds `USER_REQUEST_NOTE` to the opening message, next to the language line. *Wording: DRAFT for Michele*: "What the user asked for, in their own words: … Start from this; ask only about what it leaves open." `NEW_QUESTION_CONTEXT_TEMPLATE`'s "Nothing else is decided" is unchanged, though it now reads oddly next to the note.
- **A route that gives marks needs a test case** (`answer_probes.unseen_mark_problems`, run in `authoring_loop` after `observe_qtests`, only when the engine answered). A route scoring above 0, or with a variable score, that no case reaches (the build's own cases included) fails the round. The Author is asked for a case reaching it, "worked out from the question itself, not from the PRT's own formula". On today's questions it names exactly run 1's two follow-through routes, and both final questions pass it.
- *Other options considered:* only a line in the Planner's review instructions (that is what failed in run 2, and a rule the code can check goes in the code); checking every unreached route (routes that give 0 are already covered by the silent-marks check, and asking for them all would cost rounds); working out the follow-through value in code (no general way to know what a consistent student gets). What the code can't check, whether the expected value is right, still rests on the Author's wording and the review.

**Tests:** `test_planning_session.py` (the request is in the first message), `test_session_loop.py` (the decision's request reaches the planning session, with the language), `test_answer_probes.py` (a scoring route with no case blocks; with a case, or a route giving 0, it doesn't). The 68 affected files: 1,709 passed. The one other failure, `test_show_page_tool.py`'s missing "moodle" page, belongs to the top-bar change in progress in the same tree.

**For Michele:** the request note's wording (DRAFT); the Breaker and Student back on Sonnet (the measured answer to "model or effort": model); run 1's failing test 9; two prompt lines to write together: the Planner telling the person what a refused approval said, and the Breaker trying a wrong earlier part with the later part worked from it.

## 2026-11-09 — To do comes apart: In progress and Issues get their own places in the top bar

**Why.** Michele: "get rid of to do tab, just have in progress and issues at the top." To do held only two tabs, so every visit took a click on To do and then often a second click on a tab. The strip of tabs under the bar also cost a row on both pages.

**What was done.**
- `shell/pages.json`: the place `todo` became two places, `in_progress` (home: In progress) and `issues` (home: Issues; an issue and a batch sit under it). The To do area and its tab strip are gone. The bar now reads Questions · In progress · Issues · Moodle.
- The "what waits for you" number moved from To do to In progress. In progress is where those cards are listed, and the Waiting box's "See all n in In progress →" link goes there. The two tab counts (drafts, issues) went with the tabs. The bar shows no count on Issues, so it stays quiet.
- Words: "To do › In progress" is now "In progress" everywhere it shows (next/*.json, the Finish-later dialog, the assistants' `show_page` descriptions and their "Showing …" line), and the same for Issues. The help pages, the glossary (its To do entry removed), the mkdocs menu, the system map and the tests were updated to match.
- This reverses the 2026-10-23 choice "one In progress: To do's first tab, not a second button in the top bar".

**Other options considered.**
- *Keep To do, but open it straight on whichever tab was used last.* That saves the second click but keeps the extra row and the extra word.
- *Keep the name "To do" for one place that shows both lists on one page.* That page would be long, and the two lists have different next steps.

**Open.** The help site's screenshots (`documentation/docs/assets/screens/`) still show the tab strip. They will be up to date once they are taken again.

## 2026-11-09 — Lists that remember: To do and Questions show at once, read again behind the scenes

**Why.** Michele: "each time we load something like To do, In progress, Issues, it reloads. 1) load in the background when possible, 2) keep in memory and have a refresh button to reload the latest, 3) keep memory even from a session to another." The lists were kept only in the window's memory: every app start showed "Reading the issues from GitHub…" and empty rows until GitHub answered.

**What was done.**
- `webapp/web/src/remembered.ts`: the last answer for each list (a bank's questions, its open and closed issues, its drafts) is kept in the browser's storage, with when it was read. A page shows it at once, also right after the app is opened again.
- The page still asks again every time it opens, in the background, and swaps in the answer. This keeps the rule of 2026-10-28 (a batch makes issues and drafts on the server, out of the page's sight), now without the wait.
- In progress and Issues get the same line Questions had: "read 3 min ago" and a ⟳ button that reads the list again now (`components/Freshness.tsx`). While a read is out it says "reading…". If it fails, the older list stays and the line says it couldn't read the latest. With nothing remembered, the error card is as before.
- A bank that no longer exists (404) is forgotten, so its old list never shows in place of "There is no bank called…".

**Other options considered.**
- *Stop asking on every open, refresh only on the button.* Fewer GitHub calls, but the lists would go stale silently (the 2026-10-28 problem). A background read costs one call and nobody waits for it.
- *Remember on the server instead of in the browser.* Would survive a new browser too, but the server already keeps the bank; the slow part is GitHub, and the browser's storage is enough for one person's lists. Can move later if needed.

## 2026-11-09 — STACKER 0.2.0 on the shelf: the installer has a Releases page

**Why.** Michele: "I need to make the installable .exe and put it in the forgejo repo". Until now the installer went from hand to hand (the help said "get the installer from whoever gave you the app"). The repository has been public since 2026-11-06.

**What was done.**
- **Version 0.2.0**, the first under the name STACKER, four weeks after 0.1.2 (2026-10-14). It includes the two pieces that were waiting uncommitted: the Assistants page left to right (entry of 2026-11-05) and the three-minute wait for `npm start`. Michele chose to include them.
- **Built** with `python packaging/build_app.py`: 178 MB, unsigned. The full suite ran after the build (2877 passed), so the pages it tests are the ones that ship.
- **Published as a pre-release** on Forgejo, tag `v0.2.0`, with the .exe attached: https://git.idems.international/IDEMSInternational/STACKER/releases/tag/v0.2.0. Its notes say what Windows' "protected your PC" warning means. A signed copy is to replace the file at the same version (`docs/desktop_signing.md`).
- **The help's install page** points to the Releases page and says what to do about the warning. It was published by hand, since `PAGES_TOKEN` is still not set.

**Checked on this computer.**
- `check_build.py` on the *installed* server folder: every check passes (the lesson of 0.1.1).
- **An upgrade from our 0.1.2**, installed first into a scratch folder:
  - 0.2.0 replaces it in the same folder, with one entry in Windows' list of apps and the shortcuts renamed to STACKER;
  - the person's folder (`%APPDATA%\STACK Authoring`, 36 files) is byte for byte the same, and the keys are still in Windows' credentials.

  So the rename's plan (2026-11-05: keep the `appId` so that a new installer updates the old install) holds. Not tested: an upgrade from 0.1.0 or 0.1.1, one-click installers into `Programs\stack-authoring-desktop`. They have the same `appId`, so they should behave the same.
- A fresh install goes to `%LOCALAPPDATA%\Programs\STACKER`. An upgraded one stays where it was.

**Other options.**
- *The .exe committed into the repository:* every clone would carry 178 MB more per version, forever. A release's attachment is downloaded only by whoever wants it.
- *Wait for the signature:* the download would look safer, but the release would wait for the colleague's two signing rounds. Michele chose the pre-release now.
- *Leave the pending work out* and build from master as it was: the release wouldn't match the folder Michele works in, and a clean copy needs its own npm installs.

**Found on the way.**
- **A colleague's rebuild of the app on anastom shares our old name.** It is called "STACK Authoring", installs into `%LOCALAPPDATA%\Programs\STACK Authoring` and makes shortcuts called "STACK Authoring", exactly like our 0.1.2. Only its `appId` differs, so Windows lists the two apps separately. On a computer with both:
  - the second one installed writes into the first one's folder;
  - our upgrade to 0.2.0 removes the old "STACK Authoring" shortcuts, the other app's included.

  On this computer its shortcuts were saved and put back. A fresh 0.2.0 goes to `Programs\STACKER`, so new installs no longer collide. Whether the two also share `%APPDATA%\STACK Authoring` and the keyring's name was not checked.
- **The build needs Zensical** (`documentation/requirements.txt`) since the help went into the app (#47). It wasn't installed here, so the first build stopped at the help. Once it was installed, the second build went through.

**Asked about, not built:** a version that stops working after a set number of days. It is possible as a polite expiry: the date is written in at build time, and after it the app says the test version has ended and links to the Releases page. It can't be a lock, because the code is public and the installed files can be changed. Michele went ahead with this build without it.

**Still open.** The signature; the `PAGES_TOKEN` secret; the shared name above, to tell the colleague; the mirror's visibility.

## 2026-11-06 — Open house: STACKER is public, and its help is on the web

**Why.** Michele asked to publish the help (#47) "just in the same way in which Open App Builder does it", and to make the Forgejo repository public. On 2026-11-04 the help had waited for the move to Forgejo ("per ora facciamo senza pubblicazione"). The move is done.

**What changed.**
- `IDEMSInternational/STACKER` on Forgejo is public, and its Actions are on. The GitHub mirror stays private: Michele named the Forgejo repository only.
- The help is at https://idemsinternational.pages.idems.international/STACKER/. The first publish was sent from this computer with Michele's Forgejo token, built from master as committed.
- `.forgejo/workflows/documentation.yml` publishes it on every push to master that touches the help, or when run by hand. Open App Builder's `documentation-deploy.yml` does the same with GitHub Pages. The build steps are the mirror's (strict, glossary checked against `hints.json`). The publishing step is the South Sudan books' (the built site, packed, sent to pages.idems.international).
- When `.forgejo/workflows/` exists, Forgejo runs only that folder, so the Windows tests stay on the mirror.
- The mirror's `documentation.yml` still builds the help on every pull request, as the check. Its comment and the help's README now say where the site is.

**Other options.**
- *GitHub Pages on the mirror, Open App Builder's own route:* it needs the mirror public or a paid plan, and the code no longer lives on GitHub.
- *Michele's Forgejo token as the workflow's secret:* it carries every permission, and would sit in a public repository's CI. A token with write:repository alone is enough.

**Still open.** The `PAGES_TOKEN` Actions secret, which Michele sets by hand (a token with write:repository, under the repository's Settings › Actions › Secrets). Until then, a push builds the help but does not publish it. Also open: the mirror's visibility, and the final name (the address changes with it).

## 2026-11-05 — The pipeline lies down: left to right, on a canvas the wheel zooms and a drag moves

**Why.** Michele liked the look of the Assistants page's tree, but it ran top to bottom, so only one or two assistants showed at a time. He asked for it left to right, with the boxes a little more compact, so that all of it fits. Once he saw it compact enough to fit, he found it too cramped. He asked for it a little roomier, even if it runs off the right of the screen, with the wheel to zoom and a way to move left and right ("forse con un drag and drop?").

**What changed** (`webapp/web/src/pages/PipelinePage.tsx`, the `.pipe` rules in `app.css`):
- **Columns, not rows.** Each assistant goes in the column after everything that hands work on to it. That gives six columns: Guide, Coordinator, Planner, Reference picker, AI author, and the two students one above the other.
- **The arrows.** An arrow to the next column runs straight across, with its words just above it, wrapped to fit the gap. One that skips a column (Guide → Planner) goes over the top. One going back (to the Planner, to the Guide) goes underneath. Each runs just clear of the boxes it passes, not of the tallest column, and the lanes are placed so no two arrows cross.
- **Roomy boxes.** Each column is 216 px wide, with 112 px between columns, so most arrows' words take two lines. At 100% the graph is about 2,200 px wide.
- **The canvas** (`Canvas`):
  - the graph sits in a frame as tall as the graph at 100%;
  - the wheel zooms where the pointer is; sideways on a touchpad, it moves;
  - a drag moves the graph, from anywhere but a link, a button or a menu;
  - **Zoom out** and **Zoom in** go by steps from 40% to 150%, and **Show all** fits the whole graph in the frame;
  - a link the keyboard reaches is brought into view, because the browser's own scrolling of the frame is turned into a move.
- **The boxes are measured with offsets**, which the zoom leaves alone, and the room above and below them comes from counting the arrows.

**Known trade-off:** with the pointer over the graph, the wheel zooms instead of scrolling the page. Michele asked for the wheel. If it gets in the way, Ctrl+wheel to zoom is the usual way out.

**A crash on the way, and its fix.** For the compact version, the room above and below the boxes was at first measured from where the arrows actually went, to save about 80 px of empty space. That number fed back into the page:
- the page's height comes back as a whole number, while the boxes sit on fractions of a pixel;
- so each redraw added the leftover fraction, and the room never settled;
- on the desktop app the page redrew itself until React gave up, with error #185 ("Maximum update depth exceeded").

The browser tests missed it because there every box landed on a whole pixel. Forcing the boxes onto half pixels with a little CSS caused the same crash every time.

The fix: nothing the drawing measures can move the boxes any more. The browser test repeats the half-pixel check, and it now also checks Show all, the zoom buttons, the wheel and a drag. The measured room was an extra nobody had asked for, and it is what broke.

**Considered:**
- *Keep it vertical, with smaller boxes.* Six rows still don't fit 900 px with the menus in them.
- *Compact enough to fit the page* (columns of 132–176 px). This was built first, and it fit at 1280–1920 px, but Michele found it too cramped.
- *A plain sideways scrollbar instead of the canvas.* It moves, but it can't zoom out to see everything.
- *Leave the words off the arrows*, keeping them only in "Who passes what" below. That would allow narrower gaps, but the graph would no longer say what passes.

The help page (`documentation/docs/pages/pipeline.md`) now says "from left to right", describes the canvas and its three buttons, and its diagram is `flowchart LR`. Its picture was taken again with `tools/docs_screenshots.py --only pipeline`.

## 2026-11-05 — A new name on the door, the same keys inside: the app is STACKER

**Why.** Michele: "Change the name of the app to STACKER". He asked whether it was one edit to one variable. It wasn't: "STACK authoring" was written out in about 40 files.

**What changed.** The name people see is now STACKER:
- the window and the pages' titles, and the brand in the bar;
- the start screen and its messages;
- the installer (`STACKER-Setup-<version>.exe`) and the shortcut;
- the help;
- the lines the app writes in issues and commits ("Reported from the STACKER app").

It is set in one place for each kind of code: `agents/app_name.py` (`APP_NAME`), `webapp/web/src/shell/appName.ts`, and `desktop/package.json`'s `productName`, which the window reads with `app.getName()`. Only the static pages (the start screen, the `index.html` titles) and the help pages write it out. `agents/app_name.py` lists every copy, so the next rename (STACKER is a working name) is one edit plus those copies.

**What stays "STACK Authoring", on purpose.** These are the names an installed copy finds its things by:
- the person's folder `%APPDATA%\STACK Authoring`;
- the stored AI keys (the keyring service);
- the installer's `appId` and package name, which are what let a new installer update the old install instead of adding a second one;
- the server program's file name;
- the pages' saved preferences (`stack-authoring.*`).

Renamed, every installed copy would have started empty and lost its keys. The tests' stand-in pages keep their old titles, since those are only test data.

**Considered:** renaming the folder and the keys as well, with code that moves them across on the first start. Not done: it is a migration to get right and test on real installs, for a name that will change again.

**Found on the way:** after the edit, seven of the pages' source files (the ones checked out with Windows line endings) had an extra `\r` on every line, so git showed every line as changed. The cause isn't clear: the script keeps line endings as it finds them, and the same files in the other folders are fine. They were put right before the commit, so the change shows only the rename. If a small edit ever shows a whole file changed, look for `\r\r\n`.

## 2026-11-05 — Moved in: STACKER on IDEMS's Forgejo, its mirror on GitHub, small steps and the bench along

**Why.** Yesterday's decision (option A): IDEMS's Forgejo is the main repo, with a push mirror to GitHub so the app's reports and the Windows tests keep working. The name is a working one (Michele: "per ora chiamiamolo STACKER ma lo cambieremo", not stack-agents-michele). Michele also wanted all his work on Forgejo, small steps included ("so all of the work that I've been doing sits on Forgejo").

**Where things are now:**
- **`IDEMSInternational/STACKER` on Forgejo**, private until Michele's separate yes to go public. Its history starts fresh: one commit (`90aa4f2`) holding the files of yesterday's cleaned `c7a52a8`. The old history holds the removed questions, the old run logs, the names and the 2026-10-14 wording. Rewriting it (git filter-repo) would have changed every commit code and the codes cited in files. The full history stays in the private GitHub repo `MichelePancera/stack-agents-michele`, the archive. It keeps its name and stays open, because the apps already installed still file their reports there.
- **The 51 GitHub issues and PRs**, copied in order so their numbers stay the same (Forgejo numbers issues and PRs in one sequence), so every "#47" in the code and the log still points to the right one. Names became roles, as in the files. No @-mentions. Each one starts with a line saying where and when it was opened. The 41 comments came too, and each item's open or closed state matches GitHub's. The blind team's tester names (ana, cai, dee, Ben) are pseudonyms and stay.
- **The mirror**, `github.com/MichelePancera/STACKER`: Forgejo pushes to it on every push and every 8 hours, with a GitHub token that reaches only that repo. The tests run there (Forgejo Actions are off: no Windows runner). The app's reports arrive there as issues (`MAIN_REPO` in `agents/reporting.py`). Nothing is committed or merged there, since the next push would overwrite it. `CLAUDE.md` says so.
- **Small steps**, as one commit on the branch `small-steps` (`c27e5f7`). It holds the 36 commits of 2026-11-02 to 11-04, plus the evening of 11-04's unfinished changes, committed as found. Master's four newer commits were merged in. Three files conflicted: `.gitignore` and `CLAUDE.md` kept both sides, and the log took both sets of entries in date order. "Santiago" became "a colleague" in three files. The 37 original commits are in the archive, branch `ccr-a4bd3737-w74ld8`.
- **The bench's runs**, in the private `IDEMSInternational/STACKER-bench`, cloned into `experiments/author_bench/`: 73 runs (2026-10-21 to 11-04), plus 105 console logs that had never been tracked. Michele: "I still want small steps to have reference in order to understand how good or bad the new results are". The runs are the questions the models built from the banks' plans, so they can't be public. One empty run folder (`20261102_151940`) wasn't stored, because git keeps no empty folders.

**Fixed on the way:**
- The mirror's first test run failed on one test: `test_what_the_app_carries_exists` wanted `documentation/site`. That is the built help, which is not in git, so it exists only where the help was built. The test now treats it as it already treated `webapp/web/dist` (`BUILT_BY_THE_BUILD`). It was checked with the folder there and with it hidden, as on GitHub.
- Yesterday's entry listed which person each role stood for, which undid the roles. It now names the roles only. Two more names turned up: a cheat sheet's source line (now "MOOC U16") and one mention of private correspondence in `docs/webapp/tech_sync_addendum.md`.
- The README, the help's links and edit button, and `CLAUDE.md` point to Forgejo.

**Considered:**
- *Replaying small steps' 36 commits one by one:* not done. Each would have repeated the same conflicts and needed its own message checked for names. One commit matches master's fresh start, and the archive keeps the 36.
- *For the bench:* only the scores (`results.json`, `report.md`) in the public repo; or the runs kept on this computer only. The scores alone were not enough: their failure texts quote pieces of the questions. And on this computer alone, nothing would be backed up or shared.
- *The Forgejo token's scope:* Michele chose all permissions over a short list. A leak would also reach the org's membership and his account, while writes still wait for his yes.

**Still open:**
- Making STACKER and its mirror public (Michele's separate yes).
- Colleagues on Forgejo.
- The help on Forgejo's pages.
- The final name.
- `review_resolution.md` still sums up the security findings.
- One bench case points to a bank folder named after a colleague (`Tests/lines_intersection_for_santiago`). It must match the bank, so it stays unless the folder is renamed there.

## 2026-11-04 — Ready to go public: the questions, the tax notes and other people's names come out

**Why.** Michele: this repo moves to IDEMS's Forgejo and becomes public. Forgejo is the main repo, with a push mirror to GitHub so the reports and the Windows CI keep working there ("facciamo la A"). First: "cerca cose personali o che comunque non dovrebbero essere pubblicate". The move itself waits for the other session at work to finish.

**What the scan found.** It covered every version of every file ever in the repo (5,832) and the 50 GitHub issues and PRs. There are no keys, passwords or tokens, and the commit emails are IDEMS work addresses, plus one Gmail commit. What had to come out: questions, Michele's own tax planning, and other people's names.

**What changed** (Michele's choices, on these recommendations):
- **Questions out.** These are the retrieval snapshot in `archive/evaluation/retrieval/snapshot/` (bank questions and their logs; its scripts and README stay), the bench results in `experiments/author_bench/`, and the 99 `experiments/*.xml` run outputs. Some questions are used in real quizzes, so publishing them would publish the answers. `.gitignore` now stops both from being tracked again; until now they were tracked on purpose, as kept results. `reference/examples/` stays (Michele).
- **Tax notes out.** `docs/webapp/check_tax_terms.md` goes, and so do the lines in `checklist.md`, `attack_cost.md` and `review_resolution.md` about Michele's own regime (forfettario, INPS, employment income, and the 20-27% estimate built on it). They were the "still open" of 2026-10-14. The app is IDEMS's now, so the seller's tax is for IDEMS's accountant. The general tax, copyright and terms material stays.
- **The two security reviews out** (`attack_sec-secrets.md`, `attack_sec-injection.md`): they list the weak points of a server we have yet to build. `review_resolution.md` still sums up their findings.
- **Names become roles** in 33 files. Other people are named by their role: IDEMS, "an IDEMS colleague", "a colleague", "a STACK developer" (for private emails and calls; a published work is still cited by its author), "an earlier STACK-agents project". A bank named after a person is now "MOOC" (the bank and its folders). Which person each role stands for is written nowhere here (fixed on 2026-11-05: this list first named them); the original wording stays in the private archive.

  Michele's own name stays: he makes the decisions, and the rules cite them that way. A script made the changes, and every line it changed, beyond the plain renames, was read. One fix came out of that: a city in a textbook dataset in the mockup, which the script took for a person, was put back.
- **`CLAUDE.md`** now gives Michele's IDEMS address instead of his Gmail.
- **No licence for now** (Michele: "let's go without for the moment"). A public repo without one stays all rights reserved.

**Considered:**
- *Removing the log, or Michele's name too:* not done. The log is the record of why, and the rules cite his decisions.
- *Cutting `checklist.md`'s four tax sections whole:* tried and undone. Its source list and cross-references also serve the copyright and terms parts.

**Still to do, at the move.** Today's files are clean; the history is not. Every old version still holds:
- the removed questions;
- the old run logs (`experiments/progress_log.jsonl`, up to 11 MB a version, and the usage csv files);
- the names;
- the wording taken out on 2026-10-14.

There are two routes. One is to rewrite the history (git filter-repo): every commit code changes, and the codes cited in files need translating. The other is to start the public repo with a fresh history, with the private GitHub copy keeping the full one. To decide with Michele before the trial migration, together with whether the GitHub issues move too.

## 2026-11-04 — The help writes itself down: one documentation for people and assistants (#47)

**Why.** Michele, on issue #47: "the same structure as Open App Builder", aimed at the people using the app, mostly while they use it, and at someone about to install it; read by the pipeline's assistants as much as by people; linked to STACK's own documentation rather than retelling it ("don't be too specific on STACK: the official documentation exists for that"); modular and easy to edit, because the app will change; short, with diagrams and screenshots where they help. And: "it must be clear this is not a system to automate everything", it speeds up what it makes sense to speed up and shows where the person's choices matter; stress bank management, teamwork, issues, plans, how detailed the marking and the tests are, and that the person can step in at any moment, by hand or through the assistants. He asked for everything to be done automatically, to look at the result and ask for changes. Team run 4 (2026-11-01) had listed the words testers didn't know, and "intuitive" was the lowest score.

**What there is now.**
- `documentation/`, laid out as Open App Builder's: `mkdocs.yml` (the menu split by reader: Getting started, Using the app (a page per `pages.json` page, by place), How to, How it works, Glossary, Developers, Contributors), `docs/` (43 pages, 22 screenshots), `requirements.txt` (pinned).
- "What the app does, and what you decide" (`concepts/you-decide.md`), step by step; a "You decide" box at every decision point on the other pages.
- The glossary's first list is made from `shell/hints.json` (`tools/build_docs.py`), so the tooltip and the glossary say the same; then the app's, git's, STACK's and Moodle's words by hand.
- STACK: a line and a link. Every link goes to a page the app keeps a copy of, so the assistants are sent to that copy.
- **One text, three readers.** The site (`tools/build_docs.py`, strict); the app (`/help/`, and **Help for this page** in the ? map, which opens the page on screen; the desktop app carries it); the assistants (`read_app_docs` for the Guide, the Planner and the Coordinator: the menu, a page, or a search by words; through `reference_files`' folder "app", so Reference pages lists the pages and a person's own copy is what their assistants read).
- Screenshots made by `tools/docs_screenshots.py` on the stand-in (2 minutes, nothing billed); Settings, Setup and the Assistants page with the desktop's answers faked in the browser, as the browser test does.
- `tests/test_documentation.py` (108 checks): every listed page has its page and no page describes a gone one, menu and files agree, every page has its one line, links, pictures, anchors and STACK links lead somewhere, the glossary matches `hints.json`, every button verb in use is named. `.github/workflows/documentation.yml` builds the site on every pull request.
- `reference/app/0_overview.md` (the #34 draft no agent read) is gone: its facts are in the pages.

**Two versions, or one?** Michele asked whether the assistants need their own version. One source, two views made from it: the assistants read the same files, with each picture replaced by its alt text, links turned into paths their tool takes, a menu made from each page's `description`, and a search that weighs rare words. The writing rules (`contributors/writing-pages.md`) make one text work for both: the screen's exact words in bold, a heading per part, every fact in the text and not only in a picture, no instructions to the assistants in the pages. Other options: two hand-written versions (they drift apart, the very problem #34 names); pages for the assistants only (people couldn't see what the assistants are told); embeddings (tens of pages, not thousands: #34's option 3). Measured: the menu is about 2,300 tokens, read on demand; all the pages together about 38,000, never in a prompt.

**Other options.**
- *Material for MkDocs, as Open App Builder pins it:* in maintenance since 2025-11-05, fixes until 2026-11-05. Zensical (0.0.74) reads the same `mkdocs.yml`; going back is one command. Young: the build, Mermaid, notes, tables, anchors and the strict link check were tried first.
- *The pages under `reference/app/`, as #21's design said:* `reference_files` unchanged, but not Open App Builder's layout, and the pictures would list as pages. Chosen: `documentation/docs/`, read by `reference_files` as the folder "app", Markdown only.
- *Publishing on GitHub Pages:* a private repository needs a paid plan, and the site is public anyway. Left for Michele (#47); the build runs on every pull request and keeps the site as an artifact.
- *Screenshots by hand:* they go stale silently. *The menu in every prompt:* tokens on every turn (#34 decided on demand).

**How it was written.** Three writer agents in parallel, one per area of the app, briefed with the writing rules and told the code wins over the overview; Michele's two notes during the work (STACK only in a line, and the framing above) reached them midway. Then one independent fact-check of every page against the code: nearly every label matched word for word; it found 17 wrong or overstated claims, all corrected (the Coordinator can press a plan's Build it itself; a bank linked to Moodle refuses moving, not deleting; the desktop app shows the map on Setup's last step, not on the first bank page; the check runs "every variant the check tries", its deployed variants or ten, not every variant; rules reach the Guide, Planner, AI author and Coordinator, a bank's rules all but the Guide; and smaller ones). The site was built and looked at, the help served by the real server, and the affected tests run: 1934 passed, and one stale test (the Reference pages tab's folder list) was updated. Time and tokens: the three writers about 9–11 minutes each in parallel (730k tokens together), the fact-check 18 minutes (436k).

**Found on the way, fixed on Michele's go-ahead ("fai le varie correzioni", the same day).** The pages had been written to the code; these are where the app's own words, or one road, disagreed with it.
- Settings › AI keys said that with both keys "the recommended setup uses Grok for the Planner, the AI author and the Guide"; the code recommends Claude (`agent_settings.recommended_for_keys`). Now: "With both, every assistant runs on Claude".
- Setup's AI step named "Claude Sonnet 5" and "Claude Haiku 4.5" (`settings/parts.tsx`, `PROVIDER_SETUP`); the defaults are Sonnet 5.5 and Haiku 5.5. A test now holds those names to each agent's `agent.json` and the model registry, so the next default change can't leave them behind.
- The batch page said the Coordinator "never approves a plan"; it has `press_build_it` and its instructions say when to press it. Now it says so.
- Reference pages said "any assistant" can open a STACK documentation page or an example; only the Planner and the AI author have `read_reference_file`, and the Guide and the Coordinator reach the STACK pages the documentation links to. The Rules page's hints left out the Coordinator, who follows every layer of rules.
- **The Guide's merge skipped STACK's check.** `merge_branch_to_main`, on an explicit request in the chat, merged a draft with neither STACK's check nor the question's own tests, the one road into the bank `own_tests` didn't cover. Now each question the branch changes is checked as Add to bank checks it (`own_tests.merge_refusal`; a question whose log or description alone changed is the bank's own version and isn't). A failing test refuses the merge with the list; `add_anyway`, as the Planner's, is the person's own act once told; STACK not answering refuses it. Other options: refuse outright and send the person to the editor's **Add anyway** (the chat road weaker than the button, for no reason); take the Guide's merge away (Michele gave it full admin power on 2026-07-23, on an explicit request, and that stands: only the check is added).

**Left as they are.** The verb `see_where_it_stands` (`next/actions.json`) is shown by no page. The diagrams load Mermaid from the web: offline, the help shows them as text (the app needs the network for GitHub and the AI anyway).

**Sharing it.** Michele wanted a colleague to see it now, without publishing it. Open App Builder's is public because its repository is: a GitHub Action builds the site on every push to master and GitHub Pages serves it (open-app-builder.com). Ours is private, and GitHub Pages on a free account publishes only public repositories. So the site went up as a private page on claude.ai, for Michele to share, built with `use_directory_urls: false` so its links name each `.html` file. Public pages wait for the move of the repository to IDEMS's Forgejo, which has pages of its own (the South Sudan books are published that way). Other options he was offered: a public repository holding only the built site, GitHub Pro, making this repository public.

**Agent text: approved by Michele (2026-11-04), as drafted:** the line added to `concierge/2_talk.md`, `planner/3_talk.md` and `orchestrator/1_job.md` ("For a question about the app itself … read its documentation with read_app_docs and answer from it; when it doesn't say, say so and offer to open the page."), `read_app_docs`' description (`agents/app_docs.py`), and the Reference pages line on who reads the app's documentation. **New, after that:** the Guide's `add_anyway` ("Only when the user, told which of the question's own tests fail, still asks to merge it.", the Planner's approved line with "merge" for "add") and its refusal (`own_tests.merge_refusal`).

## 2026-11-02 — The local STACK compiles each question once, as Moodle does

**Why.** Michele: "in Moodle creating the preview is very fast, for us it's slow. Why?" Measured that morning on the local STACK (the same 4.13 build as before):

| | U09.08 (29 KB) | U10.06 (99 KB) |
|---|---|---|
| render, local | 0.45 s | 3.4 s |
| render, IDEMS's server | 1.9 s | 9.5 s |
| inside the local STACK: compiling the question | 0.25 s | 3.6–3.9 s |
| inside the local STACK: Maxima | 0.10 s | 0.13 s |

Compiling is STACK turning all of a question's CAS text (variables, text, PRTs, feedback) into Maxima code. Moodle does it once and keeps the result in its database (`compiledcache`, STACK's `question.php`, `get_cached()`), so a Moodle preview is Maxima alone. Moodle doesn't use the STACK-API: STACK is a plugin inside it. The STACK-API runs the same code outside Moodle with no database, so it empties that cache on every call (`api/util/StackQuestionLoader.php`; its config: "The API has no parser cache") and compiles again for every render, every validation while typing, every Check and every `/test`. Its README says it was "originally designed for the specific needs of the Dynexite examination system", where each student loads a question once; an author previewing the same large question dozens of times is the case it doesn't serve. IDEMS's server adds its own costs: 0.4–0.7 s of network a call, about 6 s when it wakes up, 2.5–3 times slower than this machine. Michele: "let's make the local one fast for now".

**What changed.** The `stack` container is now STACK's own image plus one file of ours (`stack-api/Dockerfile`, `stack-api/compiled_cache/`): each question's compiled form is kept between calls, as JSON exactly as Moodle stores it, in the container's `/tmp/stack-compiled` (at most 2000 questions, the least recently used dropped first). The key is the question's XML, its `<deployedseed>` lines left out (the compiled form doesn't depend on them; the preview forces one per variant), and STACK's version: any change to a question is a new key, so a stale form can't be used. A question that fails to compile is not kept, so its error comes back on every call, as before. `install.php` adds two lines to STACK's loader at build time and fails the build if the loader no longer reads as expected (a new STACK version). `docker compose up -d` builds it the first time; after a change in `stack-api/`, add `--build` (README step 4).

**Measured** on the local STACK, the same calls with and without the cache: U10.06 render **3.4–3.7 s → 0.35 s**, its question tests 5.0 s → 2.0 s; U09.08 render 0.45 s → about 0.3 s. The first call for a new or changed question still compiles (the same time as before); every later render, validation, Check and test of it doesn't. The Author's build loop gains too: its `/test` and `/render` calls repeat the same XML.

**Checked.** `tools/compare_stack_servers.py`, run twice: our build (port 3080) against STACK's own image of the same version beside it (port 3081), on U09.08, U10.06 and the test bank's two quadratic questions with plots. The render, the sample answers validated and graded, every question test (45 of 45 pass) and every plot: the same on both. The only difference was the plot file names listed in the render's `questionassets`, which change on every call; STACK's own image compared with itself shows the same difference (the tool hides those names when it fetches the plots, not in that list). `tests/test_stack_api_image.py` reads the files only (no Docker in the suite): the stack service is built from the Dockerfile with the cache, STACK's and Maxima's images are the same build, and `install.php` stops a build it can't place.

**Michele's "about 20 s" was IDEMS's server.** His app's settings pointed at IDEMS's server until 9:26 that morning (`settings.env`, changed during this work). Through our server's own path (STACK's render plus every plot fetched), U10.06 took 9.2–10.6 s there, before the 6 s or so of a server that was asleep, our own steps and MathJax; 0.3–0.4 s now on the local STACK.

**Found on the way: on STACK 4.13 no question with a plot could be shown (since 2026-10-14).** STACK 4.13 (ours since that day, and Edinburgh's) hands over a plot at `plot.php/<name>` and answers 405 at `plots/<name>`; IDEMS's older STACK only at `plots/<name>`. Our server asked `plots/` only, so on the local or Edinburgh's STACK every question with a plot showed "This version can't be shown" (the 8-plot quadratic question of the test bank, checked). `StackApiUpstream.plot` now asks the route that worked on that server before, then the other, and remembers which (`webapp/server/preview.py`); the quadratic question shows in 0.8 s locally, 5–6 s on IDEMS. `tools/compare_stack_servers.py` fetches plots the same way. Tests: `test_plots_come_from_where_each_stack_version_serves_them` (fails on the old code) and `test_a_plot_neither_route_has_is_reported_with_the_first_answer`. Not changed: the old dev UI's vendored `ui/preview_assets/stackapicalls.js` still asks `plots/`, so its plots break on 4.13 (it sets an image's address directly, with no second try).

**Other options.**
- *Keeping the compiled form in our own server:* impossible; the STACK-API neither hands it out nor accepts it. Our server already keeps whole renders (2026-10-08), which helps reopening a question but not an edited one, nor validation or Check.
- *Mounting a patched copy of STACK's loader into the container:* no build step, but a STACK update would silently run our old copy of the file; patching at build time fails loudly instead.
- *Compiling as soon as the question is read, then keeping it:* would change the order STACK does things in; keeping what the request compiled anyway leaves STACK's own flow untouched.
- *Keying on STACK's compiled inputs rather than the XML text:* more hits across tiny differences in the text, but it means serialising STACK's internal objects, which is fragile.

**Not done (Michele's call).** This is the local STACK only: desktop users are on IDEMS's server. The same change could go to STACK as a pull request (as a setting, off by default, since the stateless API is a deliberate design) and to IDEMS's server; and IDEMS could keep its server awake and give it more CPU (`docs/desktop_plan.md`, "To tell IDEMS", point 5).

## 2026-11-02 — Students in a minute; a question's own tests before the bank; the Guide reads before it says

Michele, after the evaluation of the app that morning: "students should not take so long. do 1 and 2" (1: the Guide stated what was in the bank from memory, team run 4; 2: stop Add to bank when a question's own tests fail, unless the person knowingly overrides it).

**Students: about a minute, the same tries.** In team runs 3 and 4 each student took 85 s per build (median; up to 2 minutes; the live test, 2–4), nearly always using all 20 submissions, one or two per model round: about 19 rounds of some 3 s each. STACK's replies took a fraction of a second. The time is in the rounds, not the tries: of the 48 findings with answers in team runs 2–4, 13 came from tries 1–5, 14 from 6–10, 9 from 11–15 and 12 from 16–20, so fewer tries would lose about half of what they find. So:
- one `submit_answers` or `check_answer` call carries up to 10 tries (`tries`, `checks`), each reply headed with what it was; the old single form is still read;
- the start message carries variant 1 (one round saved) and says "Send several tries in one call: it's faster. You have about a minute";
- after 60 s (`TIME_LIMIT`) every tool answers "Time's up", the turn ends, and the student is asked once to report what it tried (it was already asked once when it stopped without reporting);
- the status line says "Trying the draft as students would (about a minute)", and what each is doing.
Not measured on a real run yet (billed): the next live test or team run will show the time. Other options: fewer submissions (loses findings, above); a faster model (a Settings choice, not a code one); running the students during the Planner's review (the review judges their findings, so it would start without them); skipping them on a rebuild (a rebuild can bring a new defect).

**A question's own tests, before the bank (`agents/own_tests.py`).** STACK's check stops a build only when the right answer fails a test; a test expecting less than full marks that STACK marks otherwise is a mark the review confirms (the qtest severity split, 2026-08-13), and keeping STACK's mark writes what one variant gave into the test. On a question whose answer changes with the variant, the test then fails on the others, and nothing checked again before the merge: the live test of 2026-11-01 put such a question in the bank. Add to bank from a draft's row or the hand editor let every such mark through as a note. Now every road into the bank runs STACK's check on the exact XML going in, with the kept marks written in, on every variant, and refuses while any test fails, listing them in words ("Test 3 (“0 is never the answer”): it expects a mark of 0, STACK gives 1."); **Add anyway** beside the list is the person's own act, and the question's log says so:
- the review's Add to bank (the session's `ReviewTests`, opened by the review conversation with its draft; asked in `run_host._decide`, so the refusal comes back to the button);
- the Planner's own APPROVE where the button isn't the road (the terminal): refused by its review tool unless `add_anyway`;
- a draft's Add to bank and the hand editor's (`failing_tests` from the check they already run).
A batch row's "Add to bank again" redoes an add already made, so it isn't asked again. Other options: checking only in the review (the drafts list and the editor would still let it through); adopting a kept mark per variant (a test has one expectation for every variant: a seed-dependent answer needs a different test, the Author's or the person's call); no override (Michele asked for one, "unless the person knowingly overrides"). Not covered: a defect no test checks (team run 4's +4 marked wrong had none); the students and the review stay the road for those.

**The Guide reads before it says.** ana's round-4 check-in: the Guide made no tool call and answered from a survey seven minutes old, turning the quotient and chain rule drafts into "merged". One line in its instructions, after "Start with `survey_bank`": "What is merged, in progress or open changes while you talk: say it only from a tool call made since the user's latest message." Other option: stamping each survey with its time (the Guide would also need the time of each message; more machinery for the same rule).

**Agent text: approved by Michele (2026-11-02), as drafted:** the Guide's line above (`concierge/1_job.md`); the students' start message, "Time's up" and its re-ask (`agents/students.py`); `check_answer`'s and `submit_answers`' descriptions ("Several in one call is faster."); the Planner's `add_anyway` ("APPROVE only, and only when the user, told which of the question's own tests fail, still asks to add it.") and its refusal (`agents/planner.py`); the person's refusal words (`own_tests.REFUSAL` and the three routes').

## 2026-11-01 (after team run 4) — An old version can't slip into the bank; a draft says where it stands; repeated words name their thing; a real name to start

Michele: "do 2 3 4 5", of run 4's list.

**2. Add to bank refuses an old version (#28's first part).** In run 4 a fix ben had asked for never reached the bank: someone added the draft's earlier version while the fix was being built on ben's computer. Add to bank from In progress now refuses, in words, a draft whose newest review asked for changes that aren't built yet ("…adding it now would put the old version in the bank. Carry on with the AI to build it, then add it.") and a draft a colleague's assistant is writing (the draft's mark). Read from the draft's own history on the branch, so every computer sees the same. Still open in #28: an approval tied to the exact version a reviewer saw, cleared by any change.

**3. Where a draft stands.** Each draft row says, beside who is on it: "…'s assistant is writing it", else "Ready for review" (its newest build passed), "Changes asked: not rebuilt yet", or "Didn't pass STACK's checks" (`bank_requests.draft_stage`, from each question's history: the newest build's result, and a review that sent it back after it).

**4. Repeated words name their thing.** On a batch's page, "Send to Q2's Planner", "Open Q2's conversation", "Review Q2" instead of the same words on every row; In progress's For column names each issue by its title ("#6 Product rule") instead of "Issue #6" twice.

**5. A real name to start.** When an issue gives no name (it asks for several), Start working on this no longer fills "Question for #2": the box starts empty with an example, and Start waits for a name.

## 2026-11-01 (team run 4) — Intuitive up for two of three; four questions in the bank again; what still trips people

The same team, brief and rounds, on 2973edb (#39 and the intuitive fixes). 32 minutes; Grok $4.66; the testers' sessions about $25.7 of subscription.

**Scores (simple, intuitive, powerful, structured), run 3 → run 4:** ben 3/3/4/3 → 3/3/4/4; cai 3/3/5/4 → 3/4/4/4; dee 3/3/4/4 → 4/4/4/5; ana 3/3/4/4 → none (her report left the scores out). Intuitive: up for cai and dee, unchanged for ben. Four questions in the bank (as run 3), two more waiting for review at the end.

**What the testers said worked:** cai, "the Plan/Build/Review/bank tracker and chat made next steps clear almost everywhere"; dee, "most screens needed no explanation"; ana read who was doing what from the rows ("drafts being written by his assistant").

**What still trips them, by cause:**
- **The Guide said two questions were in the bank when they weren't** (ana), and corrected itself when challenged: a status said from memory, not from a tool. Fix for the Guide's instructions, to co-write.
- **A fix approved for a question never reached the bank** (ben): the question was added to the bank from its earlier version while the fix's build was stuck; Carry on then said the draft was gone. Nothing ties "added" to the version the reviewer saw: #28.
- **"…'s assistant is writing it" doesn't say when a draft is ready to review** (dee).
- **Two buttons with the same words on different rows** ("Send to its Planner", ben); a link named "Issue #6" twice on one screen (dee).
- **The Start dialog's default name** ("Question for #2") went through before cai could change it.
- **Over a minute of "Planner is thinking"** while it planned, with no sense of how long (cai).
- **No way to know a colleague read a comment, or to nudge them** (ana, dee); issues didn't close by themselves when their question was merged (ana; the stand-in GitHub may not close them as GitHub does: to check).
- **Words:** branch, commit, AlgEquiv, PRT, CAS-evaluate, quiet, glider, follow-through.

## 2026-11-01 (night, late) — Who is doing what (#39), and the intuitive score's causes

Michele: "we need to work on intuitive and #39". "Intuitive" was 3 for all four testers in run 3. Their 57 confusions, wishes and unknown words from runs 2 and 3, grouped by cause: who is doing what; which conversation is about which question; what waits for me; duplicates; words; silent waits.

**Who is doing what (#39).** Every row said "You" or "ana is working on it": a draft's "who" is its assignees, else whoever opened it, and ana's batch opened them all while nothing assigned anyone.
- Assigning an issue now puts the person on its open drafts too (`bank_requests.assign_work`), from the issue's page, a new Assign on each row of the Issues list, and New issue's "For whom" (optional).
- The assistants can do it when asked: the Guide's `edit_issue` takes `assign`/`unassign` (the issue and its drafts); the Coordinator's new `assign_question` puts people on a question's sub-issue and its draft. No instruction lines: each tool's description says when (only who the person named).
- Carry on with the AI puts you on the draft, as Start working on this does.
- Each draft row says whose assistant is writing it now, from the draft's mark (agents/draft_mark.py): "ben's assistant is writing it".

**Which conversation is about which question.** A running conversation no longer follows you onto another question's page (its page, editor or plan): the chat takes that question's own running conversation, or starts fresh, and the other goes on in the top bar's list. Elsewhere (lists, New question) a running one still follows. Before: the chat beside one question kept another's review under "About: Chain rule".

**What waits for me.** In progress said "Nothing here waits for you" beside drafts anyone could add; now "None of these is waiting for you. Anyone can open one, check it and add it: 5 drafts below."

**Duplicates.** Start working on this offers "The draft already made for it" first when the issue has one (with whose assistant is writing it), and carries it on instead of making a second.

**Words.** STACK's words inside an assistant's sentence (AlgEquiv, PRT, node, qtest, forbidwords, follow-through, glider, simp:false, dead branch, dummy node, reference sheet…) are dotted and show their one-line meaning when the pointer rests on them, as the app's own words already did; the missing meanings were added (`shell/hints.json`).

**Silent waits.** After Add to bank the line says "Adding it to the bank: the Planner is writing the description kept with it" instead of "Planner is thinking".

Not done: #28 (a question reaching the bank without the reviewer's check); discarding a stray draft from its row; a colleague's running conversation can't be watched from another computer (only who is writing it, now). A team run 4 would measure intuitive again.

## 2026-11-01 (after team run 3) — A draft's mark every computer sees; Carry on from their version; one chat question, no issue

Michele's "gogo" to the three decisions of the team run 3 entry.

**1. The draft's mark, on GitHub.** Work items live on one computer; the draft's pull request is what every computer reads. `agents/draft_mark.py` keeps one hidden line in it, "an assistant is writing this draft": the person's login and a time 20 minutes ahead. The one road (`work.start_question`) and the batch claim it before a Planner starts on a draft; a colleague's fresh mark refuses the start in words ("ana's assistant is writing this draft (on their computer, until about 16:40 unless it carries on). Ask ana, or carry on when it stops. Nothing was started."), on the batch's row as its problem. The scheduler renews it every 10 minutes while the Planner works and removes it when it stops; a build round's rewrite of the pull request's text (`push_and_open_pr`) keeps it; an app that was closed lets it expire. The local check comes first and the GitHub one outside the store's lock, which the scheduler shares. Other options: a pull request comment (the stand-in GitHub, which the tests and the team run use, has none, and finding one's own comment again costs a call); a label (no time, so no expiry); assigning the person on the PR (says who, not whether an assistant is writing now). Best effort, by design: GitHub away or no pull request yet never stops a start, and a by-hand save sets no mark; what slips through is caught when the second save is pushed (#43).

**3. Carry on from their version.** A question stopped on an error keeps why (`ended_why`, the run host's own words), shown on its batch row with one button: **Carry on from their version** when a colleague saved first, else Carry on with the AI. It joins the batch again through the one road. Chosen over restarting it by itself: the colleague may still be writing, and a restart nobody asked for is the kind of loop Michele wants capped.

**2. One chat question, no issue.** A new Guide tool, `start_new_question` (bank, category, name, the person's request): a `NEW` decision, no issue and no draft yet; in the app the Planner starts through the one road with "[From the app] The Guide handed you a new question; the person asked: …", and its first step makes the draft, as New question does. Changing a question already in the bank still goes through an issue in the chat (the Guide's old road for changes is resume-only; a no-issue change is a later step).

**DRAFT lines for Michele:** the Guide's `1_job.md` ("Branches and review requests belong to an issue… One new question asked for on its own, with no issue asked for, starts with `start_new_question` and has none."; `start_new_question` added to the handoff line); the tool's description; the Planner's first message above; the refusal's words.

## 2026-11-01 (team run 3) — The same team on the one road: scores up, four of six in the bank; work items don't cross computers

The same four testers, brief and rounds as run 2, on the app at 344f535 (the one road, no caps). 34 minutes; the waits between rounds ended after 2.3, 3.7 and 2.3 minutes, once no assistant was at work (a fixed wait was 8).

**Scores (simple, intuitive, powerful, structured), run 2 → run 3:** ana 2/3/4/4 → 3/3/4/4; ben none → 3/3/4/3; cai 2/3/4/3 → 3/3/5/4; dee 3/3/3/4 → 3/3/4/4. Simple is up for both who did the most; intuitive stays 3 for all four.

**Done:** four of the six questions in the bank (run 2: three), among them cai's JSXGraph question with a glider, built from plain words. The Planner caught real defects itself (ben: two different mistakes given the same hint; cai: a false horizontal-line feedback), and dee tested a question as a student before adding it.

**Costs:** Grok $6.70 for the team (with tonight's live test, $7.56); the testers' own sessions, about $29 of Claude subscription.

**What didn't work, by cause (from the servers' work items and logs, not only the reports):**
- **Work items don't cross computers.** Each person runs their own server, as each teacher runs their own desktop app, so each has its own batch store. ana's batch was writing the Quotient rule and Chain rule drafts; ben pressed Carry on with the AI on those drafts from his computer, his app found no item holding them, and started a second Planner on each. The two collided, and the second save stopped with #43's plain words ("…saved a newer version…"). The testers read it as "the same harmless save conflict". #44's protection holds only on one computer. **Proposed:** the "an assistant is writing this draft" mark goes where every computer reads it, on the draft's pull request (a label or a marker comment with the person and a time, renewed while the Planner works), set by `work.start_question` and checked by it, with the same refusal in words ("ana's assistant is writing this draft; carry on when it stops"). A decision for Michele: it writes to GitHub for every question started.
- **A question stopped by a clash stays stopped.** Q6 sat "stopped on an error" for two rounds; nobody restarted its Planner. The batch's row should say what happened and offer Carry on from the colleague's version in one click.
- **"Who is working on it" shows "You" on every row** (ana, dee): #39.
- **"Open conversation" led to an old, stopped conversation** (ana): a question whose Planner stopped keeps its last sitting.
- **dee: a question reached the bank without the reviewer's step**, and an issue stayed open when dee thought it had closed: #28 (approval tied to the question) is the road for the first.
- **Words still not understood:** PRT, follow-through, glider.
- **After Add to bank the Planner writes the description for 20 s** with no plain status.

## 2026-11-01 (live test) — One question on Grok after the one road: $0.86, merged; +4 marked wrong, and the chat still files an issue

Michele's "go on" to the billed checks. The live-test skill's road (`run_live_test.py`, every assistant on Grok: the other providers' keys blanked, as the team stand does). That road has no app around it, so the Guide's hand-over ran in its own sitting (the old way); the app's road is covered by its tests and by the team rerun that followed.

**The question:** linear congruence ax ≡ b (mod n), the smallest non-negative solution, gcd(a, n) > 1 on some variants (`number-theory/linear_congruence_ax_b_mod_n`, test bank PR #211, merged). 19 calls, $0.86, 42 minutes, most of it the two students (2–4 minutes each, in parallel).

**What worked.** The Planner took a mid-sentence change of mind well, and changed the stem when told "modulo n/d" gave the reduction away. Its first review found what the build's checks missed: a dead branch (the "too large" check compared 13 with the unevaluated 4+9), dummy nodes, and the students' real finding (0 told it was "not the smallest" when it is no solution at all). Round 2 fixed all three, with the feedback telling a non-minimal solution from a non-solution. The second review found two more: +4 scores 0, and a question test that expects 0 never to be the answer, which some seeds make it. The person approved anyway (the skill's script); both remain in the test bank's copy.

**Fixed in the agent (the live-test rule).** +4 scored 0 because the Author checked an integer with `EqualComAss`, a form test. One line in the Author's grading part: "An integer answer: `AlgEquiv`, by value; `EqualComAss` marks `+4` wrong." The Author's length cap goes from 13,150 to 13,250 characters for it (each raise has been Michele's; DRAFT).

**Found, not fixed: the chat still files an issue for one new question.** The Guide filed "New question: linear congruence…" on GitHub, unasked, because its instructions put every draft under an issue ("Branches and review requests always belong to an issue") and its hand-over needs a reserved draft. That breaks #46's condition 2 and the standing "no issue unless asked" on the chat's road; New question on its page files none. The fix is a change to the Guide's core: a single new question asked in the chat starts as New question does (no issue; the Planner's first step makes the draft), and an issue only when asked or for several questions. Proposed to Michele, not made: it rewrites a central part of the Guide's instructions.

## 2026-11-01 (late night) — No caps on money or tokens; loops with nobody in them are capped

Michele: "Let's not have caps in general for money or tokens but cap automatic loops."

**Gone:** the batch's spending cap (€10 since 2026-10-23, decision 4), with its pause, Raise the cap on the batch's page, the cap in Settings, the check before every model call (`agents/spending_guard.py`) and the European Central Bank's exchange rate it was counted in (`agents/exchange_rate.py`, the app's only call to the ECB). The Coordinator's line about the pause went too. The per-model output limits (`max_output_tokens`) stay: each is the model's own maximum, which the provider requires in every request, not a budget.

**The loops, and what caps each:**
- The Author's attempts on one build: 3 rounds, one free retry each (already).
- An agent's tool rounds in one turn, the students' rounds, a reply asked again once: already capped.
- **New:** the build rounds the Planner starts on its own. After a build its review's first turn can decide before the person says anything, and after a failed build it could retry, and retry again, with no end. Now two such retries in a row are allowed; the third waits for the person, the chat says so ("It went round 2 times on its own, so this round waits for you…"), and the Planner hears why with the person's next words. Any word from the person resets the count.
- **New, with #45:** the Coordinator's suggestions go to a Planner on their own only when the person asked; each send is a person-approved round, so the cross-check → send → rebuild cycle has the person in it.

Other options: keeping the cap but off by default (a setting nobody uses is code to keep and test); capping the outer loop by a fixed number of rounds whatever the person says (it would stop a person who wants a fourth round; only loops with nobody in them are capped).

**DRAFT lines for Michele:** the chat's line above, and what the Planner reads: "[From the app] Your retry wasn't sent: 2 rounds ran in a row without the person. Decide with them now."

## 2026-11-01 (night) — One road for every question (#46), and with it several at once (#38), no duplicates (#44), findings that reach the Planners (#45), a Stop that stops (#40)

Michele's "go on in the most automated way possible", with the bar: very usable for a first-time user and for an expert, intuitive and powerful, prompts changed only minimally, and code modular enough to become separate repos later. I settled #46's three conditions myself (`docs/one_road.md`), each easy to overturn.

**The one road.** `agents/work.py` is now the only place a question's Planner starts: New question, Change with the AI, an issue's Start working on this, Carry on with the AI, the Guide's hand-over in the chat, and a batch's own scheduler (through the same `PlannerHost.start_planner(PlannerStart)`). Its contract is one function, `start_question(Start) -> Started`, and it knows nothing of the web app. It finds the work item that holds the question (by its draft, else a running batch by its sub-issue):
- its Planner working, or a batch not at it yet: refused in words, nothing made;
- its Planner ended (kept, stopped, crashed, lost to a restart): it starts again in the same item;
- else an item of one (`single`), which the batch's scheduler follows like any batch question.

The three conditions, as built:
1. **The code manages; the Coordinator talks only when needed.** An item of one has no Coordinator turn, trial, cap, cross-check, batch page or request closing; Build it stays in its conversation. Nothing it needs depends on the Coordinator being on.
2. **No issue required.** An item's issue is 0 when there is none.
3. **Straight to the Planner.** The person talks to it in the question's conversation, beside its page.

Other options: making every question a batch with a page (a page and a Coordinator turn for one question is cost and clicks a first-timer doesn't need); keeping two roads and only sharing helpers (every fix still made twice, the reason for #46).

**The chat's road.** In the app, the Guide's hand-over now starts the Planner in a sitting of its own in the same conversation; the Planner reads the app's words, the chat shows "The Guide handed the question to the Planner.", and the Guide's sitting ends. After the question, the person's next message starts a Guide given the conversation's earlier messages, as after New question. Refused (a batch holds the question), the Guide is told why. The dev UI and the command line, with no run host, keep the old in-sitting handoff: removing it is Michele's call.

**Several at once (#38).** A question started while a Planner is in the tab's chat gets a chat of its own; the other goes on, and the top bar lists it ("1 more at work": Open, Stop), so nothing runs or bills out of sight. That is why switching away from a running conversation is no longer refused. A Guide only waiting for the person is ended instead, as before: kept, idle Guides would crowd the list.

**No duplicates (#44).** Start working on a sub-issue a running batch holds: refused while its Planner works or the batch hasn't started it ("This is question 2 of the batch for issue #10…"), else it carries on the batch's draft; no second draft. A batch reaching a sub-issue whose draft someone works on alone takes that conversation over instead of starting a second Planner on it; the person keeps talking to it, and their word still wins.

**Findings that reach the Planners (#45).** A new Coordinator tool, `suggest_changes`, keeps what the cross-check found per question; the batch page shows it under the question with **Send to its Planner** (and **Send all suggestions**). Sending is the person's own request, and the Planner builds again. The Coordinator sends by itself only when the person asked it to (Michele's open question in #45, answered that way: one click is little, and nothing changes behind the person's back).

**Stop (#40).** Two causes: the students' step waited for every student's call in flight, and a reasoning model (Grok) sends nothing while it thinks, so a Stop checked between chunks waited for the next one. Now the students' step ends at the Stop, and a watcher closes the model's stream at the Stop.

**Names (#41).** An issue that asks for several questions ("4 derivatives…", "Questions on…", or one with sub-issues) no longer names its draft: "Question for #N" until the question has a name of its own.

**Smaller.** After a restart an item of one ends, stopped (no page offers a Resume); Carry on picks it up in the same item. The batch store reads an unchanged file once (the scheduler lists every item every 2 s).

**From the team's smaller findings:**
- A build that didn't pass shows no Add to bank at all; Ask for changes is the main button. (Disabled beside "It didn't pass STACK's tests", it read as a contradiction.)
- Reference sheets show by name ("Answer tests"), not by file path.
- An issue's HTML comments are hidden, as GitHub hides them (the batch brief's markers showed raw).

**Not done, and why.** A generic fold of the chat's working steps: builds and thinking are folded already, and most of the length the testers felt was six questions in one chat, which #38 now splits; a fold of everything else would hide what an expert reads. "approve" typed in the chat starting a build: not investigated (it may have been the plan stage, where approving is building). #39 (assigning) and #37 wait.

**DRAFT agent lines, for Michele to review** (each one line, as he allowed tonight):
- Coordinator, `1_job.md`: "...; keep each question's changes with suggest_changes, and tell the person briefly." (was "tell the person, naming each question"); the tool's description.
- Planner, `7_review.md`, point 5: "...; the parts' teacher's answers agree with each other and with the question." (team run 2's Q6).
- Planner, `3_talk.md`: "Say it in the teacher's words: a STACK term (PRT, node, AlgEquiv, a test's options) only when the person used it, else what it does."
- The app's words to a Planner the Guide handed a question: "[From the app] The Guide handed this question to you, on its draft; the person is waiting for you."
- To the Guide when a hand-over is refused: "The question wasn't handed over; tell the person why, in plain words: …".

## 2026-11-01 (evening) — Colleagues see each other's work, and a draft survives two people (#42, #43); one road for every question proposed (#46)

Michele filed the team's problems as issues (#42, urgent, to #45), then proposed one pipeline for every case: the Coordinator always manages the Planners, one question or six. I agreed, with three conditions:
- the code manages, and the Coordinator assistant talks only when needed, so one question costs no more;
- no GitHub issue required for a single question;
- the person still talks straight to the question's Planner.

They are the open questions of #46. The work order: #42 and #43 first, since they sit in how the app syncs with GitHub, not in the pipeline's shape. Then the design of #46, which absorbs #38, #41 and #44, and makes #45 apply everywhere. Then the people-and-words work (#39, a shorter chat, plain words, no contradicting buttons), then a rerun of the same team.

**#42, a colleague's work never showed.** `BankBrowser` downloaded a bank once per server and answered from that copy until the refresh button. The reviewer saw an empty bank for four rounds. Now every read checks the copy's age. Older than `FRESH_FOR` (60 seconds), it downloads again, and when the download changed anything (`fetch_bank` now says so, by comparing the remote's branches before and after), that bank's lists are read afresh. A later download that fails keeps the copy there is; a first one still says it couldn't read the bank. Other options:
- A download on every read: about 1.7 s each on a real bank, the cost the 2026-09-29 change removed.
- Comparing each draft's newest commit from GitHub's list with the local copy's: exact, but it needs a field the fake GitHub doesn't give, and a one-minute delay is fine for people working in turns.
- A background download, with the page updated after: better felt speed, but the page would need telling when to re-read.

At most one download a minute per bank keeps the speed and ends the blindness.

**#43, two people's assistants on one draft.** `_push_branch` now survives a colleague's earlier push. On "[rejected]" it downloads the draft and catches up in the folder the branch is checked out in (a push can come from the shared clone):
- behind, it moves up;
- both moved, it replays this copy's commits on top of the colleague's, and pushes again.

When both changed the same lines, the draft keeps the colleague's version, this copy's commits stay on this computer under `refs/kept/<branch>/<time>` (never pushed), and the run stops with `DraftChangedElsewhere`. The person reads, in plain words, who saved the draft, when, and that they can carry on from that version. Resuming a draft catches up the same way instead of `git pull` (a merge), so "Carry on with the AI" no longer fails on every try. Other options:
- A merge commit, which would clash on the same question file, the usual case.
- Overwriting the colleague's push: their work lost.
- Pushing this copy as a new draft: a duplicate, the very thing #44 is about.

Saying "<name> is building this draft" before a second build starts is left for #44 and #46.

Tests: two copies of one bank in `tests/test_question_bank.py`. A colleague's push to other files is taken in; a clash on the same question keeps theirs, keeps ours locally, says so, and carrying on works. The browser's minute and its failure path are in `tests/test_app_service.py`, and the crash wording in `tests/test_run_status.py`.

## 2026-11-01 (later) — The blind team's second day: questions reach the bank, and colleagues can't see each other's work

The team ran again on 7ff9d30 (`C:/Users/ACER/blind-runs/team-2`). Four rounds took 46 minutes. Costs:
- **Grok:** $6.83, above the $3–5 estimated, because the coordinator ran the whole issue as a batch of six questions while the authors built theirs too.
- **Claude, on the subscription:** about $26 for 20 sessions, four of them "time's up" follow-ups for testers who ran out of turns.

**What worked.** Three questions reached the bank:
- Power rule, by ben with the AI;
- Quotient rule, from ana's batch;
- Tangent line from a graph, by cai: a working JSXGraph question built without writing any JavaScript.

The AI's review found real defects, and so did the Coordinator's cross-check.

**What didn't, by cause (read from the servers and the shared fake GitHub, not only the reports):**
- **Colleagues' work never shows up.** The reviewer saw "Nothing is written on this draft yet" on every draft and an unchanged bank in all four rounds, while three questions were merged. Each server downloads a bank (main and every branch) once, in `BankBrowser._ensure_fetched`, and answers from that copy until the person presses "Read the bank again". The drafts list comes fresh from GitHub, but what each draft holds is read from the old copy. A real app with real colleagues does the same; the stand-in only made it visible.
- **Two people's assistants on one draft: the second can never push.** cai picked up the Chain rule draft that ana's batch had started. At 08:08 both servers built it, and ana's push was refused ("fetch first"). The question stopped on the raw git error, and "Carry on with the AI" failed the same way three times, because nothing pulls before pushing. "Working on it" is a soft flag by design, so this has to be survivable.
- **The batch and the assigned authors collided.** ana ran the parent issue as a batch (six drafts) while ben and cai started the same sub-issues, which left duplicate drafts and two people "working on" each one.
- **The Coordinator's cross-check lists the defects but sends them to no one.** ana typed each fix into "Ask for changes" by hand, four times.
- **A question reached "ready for review" with a contradictory teacher's answer** (Q6: increasing everywhere and decreasing on (-1, 2)). cai caught it and the Coordinator flagged it, but the Planner's own review missed it. That is a fix for the Planner's review instructions, to write with Michele.
- **Smaller:**
  - "Add to bank" sat beside "It didn't pass STACK's tests".
  - "approve" typed in the chat started a new build round.
  - The batch brief shows as a raw HTML comment in the issue text.
  - Reference sheets show as file paths.
  - Words the testers didn't know: PRT, node, AlgEquiv, dead branch, bind_point_dual.

Scores (simple, intuitive, powerful, structured): ana 2/3/4/4, cai 2/3/4/3, dee 3/3/3/4. One report had none. "Simple" fell for the two who did the most: they had six parallel conversations, long transcripts, and fixes to send by hand.

**The wait between rounds now watches the servers** (Michele: "8 minutes fixed seems strange, why not check if it is the right time"). It waits at least a minute, then reads each server's conversations every 20 seconds, and ends once none is working, stopping or building, with `--gap` (8 minutes) as the most. A conversation waiting for the person is the team's turn, not the AI's. Other options: a fixed wait, which was a guess either way (too short in run 1, too long whenever builds finish early); or waiting for every build to reach the bank, which never happens when a build waits for a person. `rounds.json` now records each wait. Tests: `tests/test_blind_team.py`.

## 2026-11-01 — Issues say they live on GitHub; the team's four problems filed; two red runs owned up to

Michele's answers to last night's three questions: keep "Issues" but "maybe show this is from GitHub", file the team's problems as issues, and run the team again.

**Where Issues come from, said where it's read.** The page already said "An issue is the bank's GitHub issue" in its grey footnote, and none of the four testers read it. Now the page heading says "In <bank> · from GitHub". Each row's number is a link out, "#12 on GitHub ↗" (the issue's own page already had "On GitHub ↗"). The hover hint on "Issues" starts with "The bank's GitHub issues". Other options:
- "Requests", with GitHub hidden: Michele's own decision of 2026-10-23 stands.
- A GitHub logo: the icon set has none, and the words also say it to a screen reader.
- Naming the host per bank: the Issues page reads issues only through `gh` (`agents/bank_requests.py`), so today it is always GitHub. When another host is supported, this line names that host.

**Four issues filed, at Michele's request:**
- #38: a second question while the first is with the AI.
- #39: assigning an issue.
- #40: Stop takes minutes during the students' step.
- #41: a draft takes its issue's title as its name.

#39 holds a real assistant mistake. The coordinator asked how to assign an issue, and the Guide said there was no way and to write names in the text. The issue's page has **Assign**, but the Guide has no tool for it and its instructions don't mention it. The fix goes in its instructions, which Michele co-writes, so it waits in the issue instead of being written here alone. The app reference (still a draft no assistant reads) now lists Assign.

**The last "Pipeline" names.** The assistants still heard "Pipeline › Instructions", "Pipeline › Reference pages", "the Pipeline page" and "Pipeline › Rules" from four places in the code: the screen notes, the instructions tool, the assistant switch, and one error message. All four now say "Assistants". The tests feeding the old bar words were updated to what the screen sends now.

**Two red runs on GitHub, both mine.** Yesterday I reported the full suite green, but GitHub's run was red on both pushes:
- aef1f3f: the test-order leak of `DEFAULT_LOG_PATH`, already fixed in fd1d7ce.
- fd1d7ce: one error message was renamed after the full suite had run, and its test still expected "Pipeline".

The lesson: the full suite runs after the last edit, not before it. Today's push waits for a full run done after every change.

<!-- index:start (written by tools/rotate_project_log.py; edits here are overwritten) -->
## Index of earlier months

### October 2026: [log/2026-10.md](log/2026-10.md), 150 entries

- 2026-10-31 (night) — Plainer names, and the blind team's first working day
- 2026-10-31 (evening) — Blind testers: what they found, and the first fixes
- 2026-10-31 — The first page breathes: the chat as a rail, the Waiting box one line per kind
- 2026-10-30 (night) — The app's new map, built: the pages are in, and every page says what's next
- 2026-10-30 (evening) — The chat opens a quiz and its editor
- 2026-10-30 (later) — Quizzes edited on screen
- 2026-10-30 — The first quiz live test (Grok, $0.32): a quiz answers to any of its names
- 2026-10-28 — The way back to a batch: the run pill, a Batches list, lists that read GitHub again, Edit by hand
- 2026-10-27 — Kimi K3.1 Pro joins the dropdown, through OpenRouter
- 2026-10-23 (late, 9) — Every assistant's switch, model and effort at a glance; a Pipeline page with the arrows
- 2026-10-23 (late, 8) — Agents can abandon a batch and switch an assistant; the chat's window gives its column back
- 2026-10-23 (late, 7) — A batch that shows what it is doing, not what it costs
- 2026-10-23 (late, 6) — The chat's and the preview's widths can be changed
- 2026-10-23 (late, 5) — "Requests" are called Issues; the Move and Delete pop-ups say the change is made on GitHub
- 2026-10-23 (late, 4) — Move and Delete also see open quiz drafts and drafts just started (issue #33)
- 2026-10-23 (late, 3) — A moved question keeps its versions (issue #32)
- 2026-10-23 (late, 2) — The chat moves and deletes questions too (issue #31)
- 2026-10-23 (late) — The bank by hand: Move and Delete; one In progress with Merge; the chat opens on past conversations; every preview says what it shows
- 2026-10-23 (night) — Every agent reads the materials, the issues' comments and the images in them
- 2026-10-23 (evening) — Building starts from the Build it button; the Planner marks a plan ready; the orchestrator can press it
- 2026-10-23 (later) — The second live batch test (sequences, $1.59): the fixes hold; implied multiplication on by default; students on Sonnet medium
- 2026-10-23 — The live batch test's five findings fixed; the students aim high, with no hard minimum
- 2026-10-22 (the live batch test) — Three questions on straight lines, every agent on: it works, with five things to fix
- 2026-10-22 (fixes from the review)
- 2026-10-22 (the orchestrator's cross-check) — The orchestrator checks every question's final review against the batch's plan
- 2026-10-22 (session 5) — A request with several questions, run as a batch: the orchestrator
- 2026-10-22 (session 4) — Quizzes: two files in the bank, a draft to review, and a hand-over to Moodle
- 2026-10-22 (session 3) — One list of agents, and two students who try every passing draft
- 2026-10-22 (session 2) — Notes to the Author while it builds
- 2026-10-22 (end of day) — The work plan, trimmed; parallel runs made safe
- 2026-10-22 (near midnight) — The shape agreed: two student agents, talking to the Author mid-build, and a batch orchestrator
- 2026-10-22 (night, last) — Everything in the app editable: the objective we build towards
- 2026-10-22 (night, later) — A map of the whole system, with the pipeline inside it
- 2026-10-22 (late night) — Five free checks in the build, the review's two tweaks, and four prompt lines
- 2026-10-22 (later) — The agents move the screen when asked (issue #6, point 2), and "In progress" in the top bar
- 2026-10-22 — Preview of unfinished work (issue #26) and a back link that goes back (issue #23)
- 2026-10-22 (night) — A map of the pipeline as it is today, saved in docs/pipeline/
- 2026-10-22 (evening) — The critic review adopted
- 2026-10-22 (later still) — The plan names each likely mistake as the wrong answer itself
- 2026-10-22 (later) — The Author leaves EXPECT out by default
- 2026-10-22 — The Author bench, before and after the build wrote the test cases: same score, stricter, two bugs of mine
- 2026-10-21 (night, later) — Test cases written from what the engine does, not from the Author's predictions
- 2026-10-21 (night) — An Author bench: the build alone, on plans that stay the same
- 2026-10-21 (evening) — Less noise in what the Author reads, all its instructions in one place, cheaper retries
- 2026-10-21 (later) — What the Author is given, made consistent and checked: its own example was wrong, and `dispdp` was our bug
- 2026-10-21 — The names STACK forbids are fixed or named before the STACK-API; the Author's errors against the documentation
- 2026-10-20 (night, later) — The critic draft of the review instructions, measured: Grok doubles, Sonnet barely moves
- 2026-10-20 (night) — A bench for the reviewer; the Planner can ask the engine; first measurements
- 2026-10-20 (evening) — The review shows what the student sees and each node's test; a hint that is the answer is refused
- 2026-10-20 (afternoon) — Live test with a Parsons: the score fix holds; two answers given away, one test swapped
- 2026-10-20 — Mistake branches gave full marks: scores are now stated where they decide the mark
- 2026-10-19 — Any answer test, with its options (issue #24)
- 2026-10-19 — The Planner drafts early and reviews the feedback; the model answer is a question variable; issue #24
- 2026-10-19 — Sonnet 5.5 and Haiku 5.5 added, and made the defaults
- 2026-10-19 — The compression audited: one stale rule, four Planner losses put back
- 2026-10-19 — A monthly reminder to check the STACK docs copy
- 2026-10-19 — What an earlier STACK-agents project teaches us
- 2026-10-19 — Claude Opus 5.5 added to the models people can pick
- 2026-10-15 (night) — Live test: the real assistants follow what a person changes on the Agents page (issue #13, step 9)
- 2026-10-15 (night) — The agents change your copy of a part or a page, when asked (issue #13, step 8)
- 2026-10-15 (night) — The documentation on the Agents page: your own pages, switched off, added (issue #13, step 7)
- 2026-10-15 (night) — Rules: the bank's through pull requests, mine per bank, the order the person's own (issue #13, step 6)
- 2026-10-15 (evening) — The Agents page: your own copy of any part of an assistant's instructions (issue #13, steps 4–5)
- 2026-10-15 (later) — The agents' instructions split into parts (issue #13, steps 2–4)
- 2026-10-15 — How the agents' instructions are split and edited: the plan (issue #13)
- 2026-10-14 (night) — The chat in a window of its own, like the preview (issue #18)
- 2026-10-14 (night) — Remembered rules reach the agents' next turn: now tested end to end (issue #13)
- 2026-10-14 (night) — Sonnet 5 back to $2/$10; Sonnet 5.5 and Opus 5.5 priced
- 2026-10-14 (late) — The preview: Hide everywhere, and a window of its own (issue #17)
- 2026-10-14 (night) — Sorting the rules: first draft, one shared file (issue #13)
- 2026-10-14 (night) — Desktop 0.1.2: the onion reaches the installed app
- 2026-10-14 (late) — A trivial fix to the assistants' instructions becomes a pull request (issue #13 milestone 3, round 2)
- 2026-10-14 (late) — Live test of reporting: right judgement, two holes in the duplicate check fixed, one instruction sharpened (~$0.19)
- 2026-10-14 (late) — Reports to the project: a problem every user would hit is filed automatically (issue #13 milestone 3, #16; round 1)
- 2026-10-14 (late) — The Rules page never saves over an assistant's rule; it follows the chat
- 2026-10-14 (night, later) — Live test of remembering: 8 turns, every decision right ($0.12)
- 2026-10-14 (night) — The assistants remember: rules written from the chat, with Undo (issue #13, milestone 2)
- 2026-10-14 (evening) — The Rules page: the four layers, read and edited in the app (issue #13, milestone 1)
- 2026-10-14 (later) — My rules and This bank's rules reach the agents (issue #13, milestone 1)
- 2026-10-14 — The onion of rules: design agreed; the agents' prompts move into files (issue #13)
- 2026-10-14 — Internal notes on people and institutions taken out before sharing the repo
- 2026-10-14 — Question tests and STACK 4.13 (issue #9, first part)
- 2026-10-13 (late afternoon) — The preview shows JSXGraph and Parsons; thinking in progress opens in full
- 2026-10-13 (afternoon) — The chat shows the agent at work, even when the model sends no thinking
- 2026-10-13 (afternoon) — No "Reconnecting to the server" while the agent is only thinking
- 2026-10-13 (afternoon) — "What this app does": a short overview, first open and Help
- 2026-10-13 (night) — The chat starts open
- 2026-10-13 — Enter sends in the chat
- 2026-10-13 — Edinburgh's STACK server, a third choice in Settings
- 2026-10-13 (night, last) — Issue #6 part B: the plan editor, two-way with the Planner
- 2026-10-13 (night, later) — Issue #6 part A: the chat panel on every page, one conversation that survives a restart
- 2026-10-13 (night) — Issue #6 and the plan editor: the design, and Michele's answers
- 2026-10-13 (late) — The preview moves into the editor still loaded; colours in the editor's boxes
- 2026-10-13 (evening) — The installer asks for a folder (issue #3, the quick part)
- 2026-10-13 (later) — Six short fixes: a blank TRUENEXT ends the tree, two Author lines, the language and the start reach the Planner, attachments on an existing issue
- 2026-10-13 — The round of 2026-10-12, its code fixes: tests on ten variants, invented input keys and [[elseif]] refused, a made-up branch refused, attachments carried into the issue, no orphan stubs, a sitting tag in the journal
- 2026-10-12 — Requests and drafts in the web app (issue #5); work tracked in GitHub issues from now on
- 2026-10-12 — Images in the chat and the person's own materials (decision 41 settled)
- 2026-10-12 — Desktop app 0.1.1: the installed app couldn't start gh or git (WinError 6)
- 2026-10-09 — First parallel live-test pass: six runs, issue to merge; what it broke and the fixes
- 2026-10-08 — Categories start closed, opening one preloads its previews, Edit takes over the preview
- 2026-10-08 — The preview keeps STACK's renders: Edit and Back are 2.5-4 s faster
- 2026-10-08 — First installed run: a bank added on the first run didn't show until the app was reopened
- 2026-10-08 — Desktop app step 6: the installer, and how to sign it
- 2026-10-08 — Desktop app step 5: the Electron shell
- 2026-10-08 — Desktop app step 3, review: twelve defects fixed
- 2026-10-08 — Desktop app step 3, part 3: the first run and Settings pages; a hang in desktop mode fixed
- 2026-10-08 — Desktop app step 3, part 2: the server side of Settings and the first run
- 2026-10-08 — Desktop app step 3, part 1: page reloads, long tests split, one AI provider
- 2026-10-08 — Desktop app step 4: the server packaged, with its own git and gh
- 2026-10-08 — Desktop app step 3: the mockup of the first run and Settings
- 2026-10-08 — Desktop app step 2: the server in desktop mode
- 2026-10-08 — Desktop app step 1: IDEMS's STACK server against ours
- 2026-10-08 — A desktop app first (Electron); the web app paused, still the goal
- 2026-10-07 — README: what hosting the web app will need, for IDEMS
- 2026-10-07 — Phase 1, step 3: the agents in the new interface (New question, plan, build, review)
- 2026-10-07 — Phase 1, step 2: edit by hand, Check with STACK, Save draft, Add to bank, Download for Moodle
- 2026-10-07 — Phase 1, step 1: the design system, browsing a bank, and the student preview
- 2026-10-07 — Three of the mockup review's decisions, as recommended
- 2026-10-07 — The chat's "Not sent" notices could never be seen
- 2026-10-07 — The dev UI's preview says when the STACK-API isn't running
- 2026-10-07 — Phase 0 part 2: the web app's server, with the four foundations
- 2026-10-07 — Phase 0 trimmed, and its part 1: pure logic out of `ui/`, two bugs fixed
- 2026-10-07 — The mockup aligned with the plan and reviewed by five walkers
- 2026-10-07 — How multi-agent work is run: faster, fewer tokens
- 2026-10-06 — gitsync is no longer a requirement of the web app
- 2026-10-06 — Web-app plan brought up to date for the build: four foundations, honest sizes, a builder's briefing
- 2026-10-06 — Priorities after the meeting with two IDEMS colleagues
- 2026-10-06 — MOOC review: 28 questions reviewed and fixed, and one shared check for typed numbers
- 2026-10-06 — PRT nodes say what they check, in the diagram and when the Author writes them
- 2026-10-05 — The editor: preview, edit and chat on one screen
- 2026-10-05 — Materials, third version: each file in the banks you choose, shared or private in each
- 2026-10-05 — How long the real app will take to load, and long waits that say so
- 2026-10-05 — Why a new question took 13 minutes; server copies vs your own; languages, back, a bridge for a logo
- 2026-10-05 — Mockup, third notes: tags, the Concierge's tidy-up advice, one view or two, and speed
- 2026-10-05 — Mockup, second notes: the quick change, files in the chat, shared and private materials
- 2026-10-05 — The mockup after Michele's first notes: a simple view, and less on every screen
- 2026-10-04 — The mockup shows Michele's real banks
- 2026-10-04 — Cleanup session 7, part 2: the clickable mockup
- 2026-10-04 — Cleanup session 7, the plan reviewed: an IDEMS product, agents optional, shared work
- 2026-10-03 — Cleanup session 7, part 1 (D6–D10): the web-app plan, and Moodle sync through gitsync
- 2026-10-03 — An edited question's new qtest expects the score its node gives
- 2026-10-02 — Why the UI run on a bilingual question failed: a phantom `[[feedback:prt1]]`, and a check stricter than STACK
- 2026-10-02 — Cleanup session 6 (D4, D5, F1 for ui/app.py): the UI's logic moves into a service, live updates become events, and the page is split up
- 2026-10-02 — Cleanup session 5 (D1–D3): each tab its own agents and log, a Stop button, plainer words
- 2026-10-02 — Cleanup session 3 (C7 + C8): house rules into the agents, dense prompts, and what the first cut lost
- 2026-10-02 — Cleanup review E1–E4 + F2: one job per document, the log split by month, the AI SDKs pinned
- 2026-10-02 — Live-test after cleanup session 2: a real crash, caught and fixed
- 2026-10-01 — Cleanup session 2: the agents make fewer calls and send less text
- 2026-10-01 — Cleanup session 1: run logs out of git, a tidy root, and the scoped test run made the easy one

### September 2026: [log/2026-09.md](log/2026-09.md), 35 entries

- 2026-09-30 — Four hosted open models through OpenRouter; a proper message when a key is missing
- 2026-09-30 — An open model in the dropdown: Qwen3 30B-A3B, self-hosted
- 2026-09-30 (late) — The dropdowns follow the chat; an open dropdown no longer closes while an agent thinks
- 2026-09-30 (late) — The UI's five timers become one watcher that redraws only what changed
- 2026-09-30 (late) — All three panel toggles start off; editor and preview need a question
- 2026-09-30 (late) — The workspace opens with no agent running; the chat starts with "Concierge or Planner?"
- 2026-09-30 (late) — "Save & tell Planner"; Send to preview only without real-time preview; editor read-only while the Author builds
- 2026-09-30 (evening) — Live typing: the preview follows text as it's typed, through a hidden field; reversible with one switch
- 2026-09-30 — The real-time preview follows typing, not only leaving a box
- 2026-09-30 — A tag in the question text adds its INPUT/PRT section; the "New sections" box is gone
- 2026-09-30 — A failed qtest is re-run alone before it counts (STACK's runner mixes test cases up)
- 2026-09-29 (night) — PRTs edited like in Moodle; every Moodle PRT setting in the spec; "Add node" no longer wipes a Moodle PRT's settings
- 2026-09-29 (night) — The live preview swaps questions with a crossfade instead of a flash; "Fill in correct responses" fixed for numerical inputs
- 2026-09-30 (afternoon) — Layout, latest-or-not versions, a Validate spinner, and Moodle's preview features
- 2026-09-30 (later still) — Editor problems as a red alarm; Save locally in the editor; the variant beside the title
- 2026-09-30 (later) — Question tests as one section with tabs, dropdowns for choice keys, errors that clear, a louder Send to preview, a compact preview header
- 2026-09-30 — INPUT and QTEST as forms with fixed keys; every editor section folds away
- 2026-09-29 (night, later) — Live colours for markup in the "Edit by hand" boxes
- 2026-09-29 (night) — Three panel toggles (chat · editor · preview); the editor shows QUESTIONVARIABLES first
- 2026-09-29 (evening, later) — Any previewed question can be edited by hand; undo/restore per box; automatic preview
- 2026-09-29 (evening) — "Edit by hand" made the page fade in an endless loop and swallowed chat messages
- 2026-09-29 (later) — Picking a question only previews it; nothing is created unasked; the navigation row reads locally
- 2026-09-29 — Picking a question in the dev UI stays with the Concierge; it no longer launches the Planner
- 2026-09-25 — The bank tools and the import-safe hook become part of the repo, so colleagues get them too; three real bugs found by the hook on its first run
- 2026-09-24 — The preview can show a multilingual question in any of its languages
- 2026-09-24 — The MOOC batch gets a real bank the UI can open, a one-row-per-question map of the 80 "Quiz di riepilogo" MCQs, and a new remit: MCQ → non-MCQ when it stays very simple
- 2026-09-17 — Author can now delete (and create) a PRT deliberately; "Author sees every field" promoted to high priority
- 2026-09-15 — PR #2 merged: a bank Moodle's qbank_gitsync plugin already manages is now a second layout the pipeline understands; the merge closed the exact drift its own review had flagged
- 2026-09-09 — Bank/Question/Version dropdowns and a Concierge<->Planner switch in the dev UI, with the pipeline told by the system rather than by the user; plus Moodle's "Fill in correct responses" in the preview
- 2026-09-03 (afternoon) — Four live-tests, a controlled A/B on one question, and Grok 4.6 becomes the default for Concierge, Planner and Author
- 2026-09-03 (later) — Grok's caching explored: xAI's cache is automatic but per server, so every Grok call now carries a conversation-id header; a $0.07 probe settled two questions and left one honestly open
- 2026-09-03 — Grok 4.6 wired in as the second OpenAI-compatible vendor, and the "adding a model is a small, local change" promise got its first real test
- 2026-09-02 — A Planner question nobody could see: two backend text-path defects, found live with py-spy
- 2026-09-01 — The Author outgrew the 32K output budget on a Venn question, and the crash exposed a second gap: a cut-off call's cost was journaled nowhere
- 2026-09-01 — An agent's live thinking now shows in the UI while the call is still streaming, not only after it ends

### August 2026: [log/2026-08.md](log/2026-08.md), 18 entries

- 2026-08-26 (evening) — "Da ora in poi non deve più succedere": the bank holds import-safe XML only, and three guards enforce it
- 2026-08-26 — Moodle's importer fills missing XML elements with its own defaults, not STACK's: the compact bank format is no longer handed to Moodle as is
- 2026-08-26 — Venn diagrams with randomised content: researched, validated for free, and folded into the reference corpus (a new synthesised cheat-sheet + two worked examples)
- 2026-08-26 — Editing a question by hand, in the UI, mid-conversation: built. The hard part wasn't the editor — it was two traps in the Planner loops that reading the code turned up before a line was written.
- 2026-08-24 — The "empty reply" was never a blip: the Retriever was being asked to speak after its decision. Fixed structurally with terminal tools; the retry stays for the agents whose reply is the product.
- 2026-08-13 (tenth live-test, and its two bugs fixed same day) — The severity split's first live outing worked exactly as designed; the sitting then found an unprotected failure mode (an empty model reply, three identical crashes) and a cost rollup that hid what the crashes cost. Both fixed, no agent prompt touched.
- 2026-08-13 — Step 1 of the qtest reshape, BUILT: a qtest may only fail the build if its failure indicts the question. Everything else is an observation the review must resolve, verdict by verdict, with 'intended' outcomes written into the XML before merge.
- 2026-08-13 — Step 0 of the qtest observe-then-confirm reshape: one free API call answered all three open questions, and made the design simpler
- 2026-08-11 — Qtests became cheap probes: the correct answer plus trivial values, fuller suites only on explicit request
- 2026-08-11 — The ninth live-test's two structural fixes: qtest expectations are now read off the PRT being tested, and the Retriever's selection became a tool call whose schema is the corpus. Plus an honest correction: the Planner (and Claude) blamed the Author for numbers our own assembler generated.
- 2026-08-10 (ninth live-test) — One crash, one refusal that was correct, and a question that failed six rounds for a reason nobody in the loop could have fixed
- 2026-08-10 (night) — Killed a dead file instead of writing a test to guard it, and corrected a wrong premise about translations before it got built on
- 2026-08-10 (evening) — A sitting no longer dies on one bad network moment, and the Planner stopped talking to a regex. The last text-marker protocol in the pipeline is gone.
- 2026-08-10 (later still) — The inefficiency audit: the pipeline was re-buying its own context every turn. Two cache fixes through a slot built a month ago and never used, a free retry for rounds that taught nothing, and the honest answers to "what about the retriever's prompt and the repo's weight".
- 2026-08-10 (later) — Retired the RAG, and three pieces of machinery that outlived their designs. −1,491 lines, four dependencies (including torch), and one A/B that would have measured the wrong thing.
- 2026-08-10 — The engine's own complaint now reaches the Planner. Defect 1 of the four live sittings, fixed: a failed build stopped being "Build FAILED (stuck_error)" and started saying what STACK actually said, for every failed round.
- 2026-08-01 (later) — Four live-test sittings, two of which died before writing a single cost row. Three prompt rules learned the hard way, one durability fix, and five defects found that are NOT fixed yet.
- 2026-08-01 — Repo cleanup after a week of large changes: the suite got 23% faster without losing a test, and the experiment harness stopped measuring a prompt the pipeline no longer uses.

### July 2026: [log/2026-07.md](log/2026-07.md), 199 entries

- 2026-07-31 (later still, part three) — Rewrote the Planner's prompt around what it *produces*. Prose 7,363 → 3,922 tokens, and a sentence telling it the Retriever was unsteerable came out, six hours after we gave it the power to steer the Retriever.
- 2026-07-31 (later still, part two) — The menu stopped being an inventory, and the Planner started naming cheat-sheets. ~6,850 tokens off every round, and the one agent that knows what a question is *for* can now influence what the build reads.
- 2026-07-31 (later still) — Retired the always-injected reference block. The Author's prompt went 25,900 → 11,400 tokens, the Planner's lost the same 14,000, and the corpus stopped having two generations of itself running at once.
- 2026-07-31 (later) — Concierge stopped writing text blocks for a parser and started making tool calls. Its prompt went 375 → 89 lines, what the model reads more than halved, one recurring live bug became unrepresentable, and its session loop lost most of its machinery.
- 2026-07-31 — Retired the Reviewer; the Author owns the whole question. Built the Retriever → Author ↔ STACK-API build phase, in memory rather than through git. Steps 2–6 of the post-Planner rewire, in one green commit.
- 2026-07-31 (design session, later) — Settled the agent topology from the other direction: split by *role*, never by question part; the critic is Planner + the user, not another model; the loop cap is a diagnostic, not a budget; and the pipeline is a cycle that opens and closes at Concierge. Design only, nothing built, nothing billed.
- 2026-07-31 — Retrospective: swapping one agent (promote Author, drop Reviewer) should have been ~a swap, but it's a 20-file / ~30–50-test change. Why, and the structural fixes so the NEXT one is cheap. (Nothing built here — a lessons entry + TODO items.)
- 2026-07-31 — Reframed qtests + grading around one convention (AlgEquiv against a Maxima flag), built the `Grading_recipes` sheet from STACK's own source, and decided the post-planner loop's redesign: retriever → full-scope author → STACK-API, no Reviewer. Committing the framing; the pipeline rewire is next.
- 2026-07-30 — Built the cheat-sheet layer: distilled the entire on-demand STACK doc corpus into 59 retrieval-atom sheets. This is the "re-shape the corpus" step the design entry below called for. Local work only, nothing billed, nothing committed.
- 2026-07-30 — Revisited "why not LangGraph" against the codebase as it now stands. Decision unchanged (don't migrate), but for almost entirely different reasons, and with a concrete trigger to look again. Nothing built, nothing billed.
- 2026-07-30 — Design session: settled a v1 direction for how STACK documentation is structured and retrieved, and the routing rule for what goes where. Nothing built yet, nothing billed.
- 2026-07-29 — Froze the only labelled retrieval data we have, and built a deterministic construct→page table to test the "is this even a search problem?" hypothesis
- 2026-07-28 — Two real Moodle-import bugs found by hand-review, both fixed at the deterministic layer, neither ever exercised the local STACK-API
- 2026-07-28 — Closed "crack 1": the writer can now INSERT and REMOVE elements, so adding an input no longer resets other PRTs
- 2026-07-26 — Multilingual `[[lang]]` blocks silently disable qtests on the local STACK API — and `check_question()` reported that as "passed"
- 2026-07-26 — Validated the XML-as-source-of-truth redesign LIVE: a real billed pipeline run, both write paths, no fields file
- 2026-07-26 — XML-as-source-of-truth, steps 4–5: wired the pipeline to the bridge, dropped the fields file, and proved it byte-for-byte on all 18 real bank questions
- 2026-07-26 — Making the `.xml` the single source of truth: an in-memory "fields" interface over the XML (steps 1–3 of 5 built)
- 2026-07-24 — A seventh bug from the same day: resuming a branch trusted a closed PR as if it were open, crashing the merge at the very end of an approved session
- 2026-07-24 — Five real bugs from one `/live-test U7.01` session (review + a follow-up bilingual-PRT-feedback fix), plus deleting an oversized, low-value on-demand doc
- 2026-07-24 — Revised the 2026-07-09 "never migrate flat questions" decision: an imported/legacy question now migrates itself, automatically, the first time anyone edits it
- 2026-07-24 — Two more real bugs from the same U3.08 live session: disabling both Author and Reviewer skipped validation entirely, and Planner's final-description write rendered as a redundant plan bubble
- 2026-07-24 — Two confirmation-fatigue fixes from the same 2026-07-23 U3.08 session: reworded the build-round pause, and taught Planner not to re-ask an already-agreed settings toggle
- 2026-07-23 — Ninth live test: six more real bugs found and fixed, across a full day of runs
- 2026-07-23 — Gave Concierge full admin power over a bank's repo (read/write/delete anything, branch/merge/push straight to `main`, no PR) — gated only on the user's explicit, current say-so, with no extra "confirm which bank" step
- 2026-07-23 — Made running several live tests in parallel actually reliable: a configurable turn-dir, and retry-with-backoff for transient errors in both the model backends and the shared question-bank git clone
- 2026-07-23 — Eighth live test: two Concierge crash bugs on a retry, and a second, distinct root cause behind Reviewer's PRT/QTEST content silently vanishing
- 2026-07-22 — Seventh live test: Concierge truncated a bank name in its own handoff block, and Reviewer's real PRT/QTEST rebuild silently vanished — a new variant of today's earlier SELF_FIX_DIFF bug that the existing fix doesn't catch
- 2026-07-22 — Fixed Finding 1 above: Concierge's "Question banks" section now tells it to copy the bank name byte-for-byte
- 2026-07-22 — Sixth live test attempt crashed resuming a months-old branch on Windows ("Filename too long"); `core.longpaths` now set unconditionally on every worktree creation
- 2026-07-22 — Fifth live test: Reviewer wrote "SELF_FIX_DIFF: (not applicable)" alongside a real self-fix, dumping the actual new PRT/QTEST content as unparseable loose text instead
- 2026-07-22 — Fourth live test: Author's second real randomization mistake the same day, self-corrected within the same round (cheap), and a further sharpened core doc so it doesn't need to
- 2026-07-22 — Third live test's two build-time findings: Author's `nth`-vs-`rand()` randomization bug (real, documentation-retrieval fix), and Planner's confidently-wrong bug diagnosis (disproven by git diff, not what it first looked like)
- 2026-07-22 — Live-test crash: a missing tool-argument (`preview_question({})`) threw a raw `KeyError` and killed the whole pipeline; fixed the code gap and taught Concierge not to make the call that triggered it
- 2026-07-22 — Second live-test crash the same session: a transient network blip during `git fetch` also killed the whole pipeline; made the housekeeping sweep it happened in resilient instead
- 2026-07-22 — Fixed `run_review.py` (stale since 2026-07-03) into a real, cheap Reviewer-only smoke test, and found a second real "coincidental-pass" qtest bug with it immediately
- 2026-07-22 — Made all four agents faster (effort defaults rebuilt around measured wall-clock, not just cost), and gave Reviewer a compact PRT/QTEST spec instead of raw XML
- 2026-07-21 — Third live test, mixed backend (Concierge on DeepSeek, Planner/Author/Reviewer on Claude Sonnet 5 at their RECOMMENDED defaults): a much cleaner build, and the first real signal that Sonnet's Planner/Reviewer reasoning held up more solidly than DeepSeek's did on a comparable task
- 2026-07-21 — Second full DeepSeek live test (all four agents, high/max effort): a clean merge after 4 plan↔build↔review rounds, and a first attempt at separating "the model" from "the pipeline" in what went wrong
- 2026-07-21 — Fixed two real bugs found by the first full DeepSeek live test: an embedded code fence silently discarding Reviewer's whole verdict, and a malformed self-fix only ever caught by a real STACK-API round-trip
- 2026-07-21 — Added DeepSeek V4 Pro as a second, model-agnostic backend (the abstraction's first real exercise on the *provider* axis)
- 2026-07-21 — First recorded live-test: found and fixed a `git worktree` Windows path-length bug blocking all new-question creation
- 2026-07-21 — A record/replay backend, so orchestration regressions can be caught without a billed live test
- 2026-07-20 — Concurrent editing sessions against the same bank, via `git worktree`
- 2026-07-20 — Three bugs fixed: `read_issue` ignored the session's bank, Planner reopened settled ground right after approval, and a PHP empty-array crash in the STACK-API client
- 2026-07-20 — Concierge can now edit existing GitHub issues, and its tool-round cap is far higher
- 2026-07-20 — Three bugs found in one live run (18-issue chained cap, a branch-name-length crash, and a $1.30 uncached-history session), all fixed
- 2026-07-19 — Reorganized local folders, created a second real bank, and built multi-bank support for Concierge
- 2026-07-19 — Live-tested the redesigned build-round pause; found and fixed a real APPROVE-vs-REJECT bug live
- 2026-07-19 — Closed four items from PR #40's own findings: full-rewrite regression warning, real Planner enable/disable wiring, AlgEquiv-preference guidance, and cross-agent pipeline awareness
- 2026-07-19 — Split Author's and Reviewer's system prompts apart, without losing the shared prompt cache
- 2026-07-19 — Live-tested the issue-linked-branch feature's parent/child fix; found and fixed a harness race, a chaining gap, and a real PR-body bug that silently broke every issue auto-close
- 2026-07-19 — Live-tested the previous entry's fixes; found the testoptions table itself was the wrong shape, and redesigned the trivial PRT to a fixed tautology
- 2026-07-19 — Closed the structural gap Bug 2 exposed: a complete testoptions table, and a circuit breaker for failures no rewrite can fix
- 2026-07-18 — Live-tested the issue-linked-branch feature: the core mechanism works; found and fixed two real bugs
- 2026-07-18 — Built the issue-linked-branch feature: Concierge now creates/shapes real GitHub issues, and no session starts without one
- 2026-07-18 — New objective: prepare the pipeline for heavily reviewing many year-1 university questions; two short-term goals set
- 2026-07-18 — Live-tested per-agent enable/disable, cache-TTL, and live model-switching; found and fixed two real bugs
- 2026-07-18 — Re-confirmed the foundation live, then removed PRT/QTEST from Author's scope entirely
- 2026-07-18 — Live-tested the day's changes; hit a real crash; built a deterministic Author-scope guard
- 2026-07-18 — Co-designed and built a mitigation for Reviewer's cross-round recall gap (KEY_FACTS)
- 2026-07-18 — Fixed the "no window to act on Planner's suggestion" finding from the entry below
- 2026-07-18 — Live-tested both bug fixes; confirmed Planner suggests enable/disable unprompted; two new findings
- 2026-07-18 — Fixed the two bugs the enable/disable live test found
- 2026-07-17 — Solo-drafted Planner's enable/disable/model prompt section; live-tested the whole feature end to end
- 2026-07-17 — Built Planner-owned per-agent enable/disable, and made model live-changeable
- 2026-07-17 — Live-tested the Author/Reviewer role reshape; two real findings, one design-friction note
- 2026-07-17 — Built the Author/Reviewer role reshape (Change 2 of the two designed earlier the same day)
- 2026-07-17 — Designed two large changes: Planner-owned agent enable/disable, and the Author/Reviewer role reshape
- 2026-07-17 — Live-tested lifting the "exactly ONE qtest case" rule; cap reaffirmed after real findings on both sides
- 2026-07-16 — Live-tested the CDATA/XML-wrapper fix (confirmed clean); opened the "reinstate multiple qtests?" question
- 2026-07-16 — Session-scoping the three process globals, so a web service stays possible
- 2026-07-16 — Renamed the Moodle export button, and gave the chat UI a real title
- 2026-07-16 — One place for per-agent model/effort, and sliders that reach a running pipeline
- 2026-07-16 — Audited every STACK-API failure in the project's history; fixed the one still-recurring gap
- 2026-07-16 — Opened a new TODO track: agent quality & system architecture
- 2026-07-16 — Made "keep the test suite current" a written rule, not an intention
- 2026-07-16 — Built the test suite (117 tests), and confirmed the multilingual pass live
- 2026-07-16 — `showvalidation` left on for MCQ inputs echoes a meaningless raw identifier — Author had the rule, never followed it
- 2026-07-16 — Raised Author back to `effort="medium"`, kept the rest at `"low"`
- 2026-07-16 — Prepared this repo to be shared with a colleague; revised to a shared question bank with full admin access
- 2026-07-16 — The preview could only ever show variant 1; and the UI buried thinking under 225k characters of XML
- 2026-07-16 — Live run died on a fresh EDIT of a never-merged question; and 18% of every chat bubble was raw machine output
- 2026-07-16 — "Push to Moodle" — researched first, and it turned out Moodle can't be pushed to
- 2026-07-16 — The Concierge is now a hub you come back to, not a one-shot gate — and its calls were never being cost-tracked
- 2026-07-16 — The preview panel now follows the question in play, instead of only lighting up at Planner review
- 2026-07-15 — Added `docs/architecture.html`, a standalone visual overview for sharing outside this repo
- 2026-07-14 — Lowered Author's effort to match the rest of the pipeline; explicitly kept Reviewer on Sonnet after checking the record first
- 2026-07-14 — Planner didn't know about the new core cheat sheets, so it kept recommending docs Author already had
- 2026-07-14 — Turned 17 always-loaded core docs into dense cheat sheets, moved their full prose originals on-demand
- 2026-07-14 — Also trimmed the two remaining large core examples to minimal XML, live-tested the whole set, and found (then mis-then-correctly-diagnosed) a real answer-test authoring bug along the way
- 2026-07-13 — Fixed `split_reference_pointers()`'s identical latent parsing flaw, same day as its sibling
- 2026-07-13 — Fixed a real bug: `split_additional_languages()` could parse Planner's own trailing question as a "language"
- 2026-07-13 — First real live test of old-question editing crashed on a Windows `git show` "Filename too long" bug; fixed by dropping the combined `rev:path` argument entirely
- 2026-07-13 — Planner now reconstructs a description for old questions that predate this system's 3-file convention
- 2026-07-09 — Resolved the "thinking not showing" mystery: not a bug, just too subtle to notice; killed a leftover process
- 2026-07-09 — Working indicator moved to a toast; Concierge's confirmations consolidated
- 2026-07-09 — Added a fourth Planner decision, PAUSE, fixing the REJECT-always-retries bug
- 2026-07-09 — Diagnosed why the `infinitude_of_primes` build actually failed (STACK/Maxima authoring, not this project's code)
- 2026-07-09 — Three more UI fixes; and a real, confirmed bug in the REJECT/retry orchestration (not yet fixed — needs Michele's design call)
- 2026-07-09 — First real use of the UI surfaced four real bugs: two UI, two pipeline
- 2026-07-09 — First UI slice built: a Streamlit chat window driving the full pipeline
- 2026-07-09 — Multilingual questions redesigned as a separate finishing pass, built end to end
- 2026-07-09 — Michele proposed a minimalistic dev UI, bundling five features; feasibility discussed, not yet built
- 2026-07-09 — Diagnosed a real live-run merge failure and a Reviewer scope-creep bug; added Planner's own reference-doc recommendations
- 2026-07-08 — Third live run: the `expectedpenalty` rule from the second live run was wrong; corrected with direct evidence, plus a `/live-test` command and a live-progress-monitor fix
- 2026-07-08 — Second live run: a real qtest-penalty bug and a real "approve a failed build" bug, both found and fixed
- 2026-07-08 — Abandon detection moved from a fixed word list to Planner/Concierge's own judgment; standing consent rule clarified as being about Claude Code, not the in-app agents
- 2026-07-08 — Editing sessions now show Planner the question's last-approved description, not just the raw XML
- 2026-07-08 — Final-description now gets its own "IMPLEMENTATION NOTES" section
- 2026-07-08 — Reviewer's self-fixes now express as diffs, not full rewrites
- 2026-07-08 — Gitsync's default-diffing, logged for later: a real token-saving idea, not yet worth building
- 2026-07-08 — New Concierge action idea, flagged before the first live test (not built)
- 2026-07-08 — Three requested features built: discard-only-this-session, Concierge stop-after-creation, third per-question plan file
- 2026-07-08 — Diff vs. full rewrite cost crossover: unified into one self-selecting mechanism
- 2026-07-08 — Noted for later: how agents gather their context from GitHub
- 2026-07-08 — GitHub is now live at every commit, not just once a build round first passes; Concierge's future issue-linked-branch role captured for later
- 2026-07-08 — Two more real gaps found and fixed straight after the first live run
- 2026-07-08 — First real live run: found and fixed a real bug that silently discarded an approval
- 2026-07-08 — Test list for the first real, billed live run
- 2026-07-08 — Stage 5e complete: planned_authoring.py rewired end to end, full pipeline verified offline
- 2026-07-08 — Narrowed scope back down for now; built the Concierge; restored the diff mechanism into the stateless-via-GitHub pipeline
- 2026-07-07 — Scope update: this becomes a question-bank management system; Concierge can raise issues; a third per-question file is coming
- 2026-07-07 — Stage 5d: delete_branch()
- 2026-07-07 — Stage 5c: planning_session.py rewired stateless-via-GitHub
- 2026-07-07 — Metadata + stateless-via-GitHub redesign: Stages 1-5b built
- 2026-07-07 — Fixed: save-path validation, and Planner's unnecessary full-plan rewrite
- 2026-07-07 — Cross-agent reference-fetch cache: built and verified offline
- 2026-07-07 — New-question round 1 only: unified the build dispatch with editing
- 2026-07-07 — Diff-mechanism cost/reliability limits, understood and consciously accepted for now
- 2026-07-07 — Two more end-of-session notes from Michele, queued for next time
- 2026-07-07 — First full new-question live run; real bug found: the save-path prompt trusts raw input blindly
- 2026-07-06 — Planner content co-authoring, first batch agreed: role, STACK-tools guide, 2-pattern library
- 2026-07-07 — Fixed a real gap: new-question sessions now go through the question bank too
- 2026-07-07 — Future item noted: ask the user up front, edit-from-list vs. create-new
- 2026-07-07 — Stage 4 built: full integration into agents/planned_authoring.py
- 2026-07-07 — Stage 3 built: agents/question_bank.py (git/gh plumbing); a real path-escape bug found and fixed
- 2026-07-06 — Planner was too verbose; added an explicit conciseness rule
- 2026-07-06 — Question-bank diff-based editing feature: full design planned; Stage 0 (diff application) built and tested
- 2026-07-06 — Removed word-matching for approve/reject entirely; Planner's own signal is now the sole source of truth
- 2026-07-06 — Fixed a hung review conversation; made follow-through marking the default
- 2026-07-06 — Real bug: unescaped CASText braces crashed the first full pipeline run
- 2026-07-06 — Four UX/correctness fixes from live-testing feedback
- 2026-07-06 — Cost of the first Planner test; added run_planner_only.py
- 2026-07-06 — First live Planner test; three real process gaps found and fixed
- 2026-07-06 — Planner implemented: full Plan<->Build<->Review pipeline built and wired
- 2026-07-06 — Planner content complete: house-style pedagogy + final-plan output format agreed
- 2026-07-06 — Mined Sangwin (2013) into Author's prompt and Planner's reference material
- 2026-07-06 — Outer Plan↔Build↔Review loop: full control-flow design agreed
- 2026-07-06 — Michele wants to co-author every agent's system prompt, not just review it after
- 2026-07-06 — Planner design agreed: interactive chat, session-level cost consent
- 2026-07-06 — Feedback placement preference; fixed a real inconsistency it surfaced in the curated examples
- 2026-07-06 — Real Moodle import confirmed working; CDATA fix closed out
- 2026-07-06 — Structured live-progress logging, built with the future UI in mind
- 2026-07-06 — First clean success of the full pipeline; added per-agent backend support
- 2026-07-06 — Improvement vs. bug: only genuine bugs escalate to Author now; richer live Reviewer logging
- 2026-07-06 — Investigated qtest answer-note matching directly against the API: the documented behavior doesn't hold, found a working pattern empirically
- 2026-07-06 — Found and fixed a real gap in error messages fed back to Author: the useful detail was one level deeper than we were reading
- 2026-07-06 — Escalation path exercised for real with Sonnet as Reviewer: mechanics work, surfaced a genuine qtest-vs-randomization limitation
- 2026-07-06 — Real Moodle import failure exposes a gap between the STACK API and Moodle's actual importer; fixed
- 2026-07-06 — Built the full Author↔Reviewer↔STACK-API pipeline (verified with mocks, not yet run for real)
- 2026-07-06 — Full Author↔Reviewer↔STACK-API pipeline designed (not yet built)
- 2026-07-06 — Built the rendered-output content scan; gave Reviewer edit authority
- 2026-07-05 — Reflection on the cubic-critical-points run: concrete case for Planner + a human approval gate; Author's prompt to get its first deliberate review
- 2026-07-04 — First real end-to-end run of the Author↔API validation loop (deliberately using Haiku); found and fixed a real fence-stripping gap
- 2026-07-04 — STACK API deployed and verified working end-to-end (real bugs found and fixed along the way)
- 2026-07-04 — Author now writes real <qtest> cases; built the Author↔STACK-API validation loop (not yet runnable — API not deployed)
- 2026-07-04 — Moved all remaining core STACK docs to on-demand (core = examples only); not yet tested
- 2026-07-04 — Broadened Author's system-prompt framing to be mode-agnostic
- 2026-07-04 — Reviewer test result + Planner design + pipeline sketch (all still open)
- 2026-07-04 — Built a first Reviewer agent (report-only, not yet run)
- 2026-07-04 — Paused to rethink the end-product vision (still ongoing)
- 2026-07-03 — First genuinely on-demand-dependent test (Parsons + multilingual √2 proof): hints worked, one real infra bug found and fixed
- 2026-07-03 — Added "when to use" hints to the on-demand doc menu
- 2026-07-03 — First minimal-XML test: dramatic cost win, one real bug found and fixed
- 2026-07-03 — A STACK developer's reply: STACK already fills in defaults for minimal XML
- 2026-07-03 — Entered a deliberate "optimization phase"; researched output-cost reduction
- 2026-07-03 — Added a graceful fallback when the tool-round limit is hit
- 2026-07-03 — Lowered the tool-use round limit to 3, made it explain itself when hit
- 2026-07-03 — First successful real Moodle import; fixed ugly hand-rolled sign formatting
- 2026-07-03 — Added visible progress narration (thinking summaries) during a run
- 2026-07-03 — Found a real Maxima syntax bug via actually previewing a question in Moodle
- 2026-07-03 — Author no longer produces qtest; fixed the markdown-fence bug affecting every prior run
- 2026-07-03 — Found and fixed a truncated-output bug; added streaming for large responses
- 2026-07-03 — Built the core/on-demand mechanism; found and fixed a real cost-tracking bug
- 2026-07-03 — Designed the core/on-demand delivery mechanism (not yet built)
- 2026-07-03 — First commit, and a new private GitHub repo for stack-agents-michele
- 2026-07-03 — Set up reference/examples/ (core + on-demand), decided on 3 example questions
- 2026-07-03 — Added Languages.md to core; multilingual requirement noted for example questions
- 2026-07-03 — Trimmed core further, down to 46,006 tokens (14 files)
- 2026-07-03 — Split reference/stack-docs/ into physical core/ and on-demand/ folders
- 2026-07-03 — Rough plan for next session (tentative, not yet started)
- 2026-07-03 — Finalized the core vs. on-demand documentation split, file by file
- 2026-07-03 — Created README.md, with the Anthropic-specific caching caveat front and center
- 2026-07-03 — Reference documentation strategy: core (static) vs. optional (on-demand)
- 2026-07-02 — Added token-usage and cost logging for every agent run
- 2026-07-02 — Switched agent backend from Claude Code CLI to the direct Anthropic API
- 2026-07-02 — First housekeeping step: cleaned up the stray file in the questions repo
- 2026-07-02 — Project kickoff: vision and architecture decisions

<!-- index:end -->
