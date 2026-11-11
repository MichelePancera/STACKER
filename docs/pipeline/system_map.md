# The whole system around the pipeline

State of the code: **22 October 2026, commit `1641969`**; the web app's pages and shared parts
(and the lines on Settings › Assistants) as of **30 October 2026**, after the UI restructure
with all its page slices in (`docs/ui_restructure.md`; log of that night), and the walk
round's polish of **31 October 2026** (the editor's chat rail, the dock's rule for ended
conversations, the run pill's few words). This covers everything
outside the pipeline: the screens, the web server, the app core, the other ways
in, and the files and outside services. The pipeline itself is in
`pipeline_map.md`. The graph of both is `system-graph.js`, published as
https://claude.ai/artifact/8CF32FDq4pVrkRMt4GRxG4.


**Words on screen (since 2026-10-31).** The code keeps its names; the screen says: **Assistants** for the `pipeline` place and page, **Guide** for the `concierge`, **Coordinator** for the `orchestrator`, **Tricky student** for the `breaker`, **What it does** for a `1_job.md` part, **STACK accepts it** for the build chip. Where this map says the old word, read the new one on screen.

## Ways in

All of them reach the same pipeline through `agents/pipeline_runner.run_and_report`.

| Way in | Launch | Path to the pipeline |
|---|---|---|
| Desktop app | Start menu (NSIS installer, per user) | Electron → `python -m webapp.server.desktop` (bundled `stack-authoring-server.exe`) → web app below |
| Web app | `webapp/server` + `webapp/web` (README) | page → FastAPI route → `run_host` → `app_service.AgentRun` → `run_and_report` |
| Streamlit dev UI | `streamlit run ui/app.py` | page → `app_service.AgentRun` directly (no web server) → `run_and_report` |
| Terminal | `run_planned_experiment.py`, `run_live_test.py` | `run_and_report`; the live test swaps `input()` for a file exchange (`agents/turn_bridge.py`, `live_test_turns/`) |
| Claude Code skills | `.claude/commands/live-test.md`, `stackify-textbook.md` | live-test → `run_live_test.py`; stackify-textbook uses `textbook-stack/` and the STACK-API, **not** this repo's agents |

**Billed one-off scripts** in `scripts/`:
- `run_experiment.py`: the Author alone;
- `run_retriever_loop_experiment.py`: the Retriever → Author → STACK loop, with no git;
- `run_grok_cache_probe.py`: a probe of xAI's prompt caching.

**Record and replay.** Any run can be recorded once (`--record`) and replayed for free (`agents/replay_backend.py`). Replay is not safe on the full pipeline, because the git and GitHub side effects would still happen for real.

## Desktop app (`desktop/`, `packaging/`)

- **Electron shell** (Electron 44, `desktop/package.json` 0.2.1):
  - `src/main.js` and `server.js` start the server with `--data-dir` and `--watch-stdin`, wait up to 60 s for a READY line with the port, then open a window on `127.0.0.1:<port>`;
  - closing stdin stops the server, which is killed if it doesn't stop in time;
  - only one copy can run at a time.
- **Window** (`window.js`, `preload.js`): pages get no Node and run sandboxed; web links open in the system browser. The page sees only `window.stackDesktop` (`pickFolder`, `openFolder`, `openExternal`).
- **Server executable:** `packaging/entry.py`, built by PyInstaller. It either runs the desktop server, or runs `check-import-safe FILE...` for the bank pre-commit hook, because the installed app has no Python.
- **Build:** `packaging/build_app.py` runs the whole chain:
  1. `fetch_tools.py` downloads MinGit and gh, pinned by SHA-256;
  2. the web build;
  3. `build_server.py`;
  4. `check_build.py`;
  5. electron-builder → `packaging/build/app/STACKER-Setup-<ver>.exe` (NSIS, current user, `%LOCALAPPDATA%\Programs\stack-authoring-desktop`).
- **Signing** is by hand in two rounds (`docs/desktop_signing.md`). There is no auto-update. Windows only.
- **Data:** `%APPDATA%\STACK Authoring`. It holds `settings.env`, `question_banks.json`, `assistants.json`, `app.json`, `logs\`, `moodle_exports\`, `materials`, the conversations, and `window\` (Chromium's files).

## Web app: pages (`webapp/web/src/`, React + Vite; calls through `api.ts`)

**The page list** (since 2026-10-30, `shell/pages.json`, read by `shell/pages.ts`): one entry per page
with its address, its place in the top bar, basic or expert, its name, its parent (the back link),
what the assistants call it (`agent`, the names of `agents/show_page_tool.py`) and what the "Sees:"
line calls it (`screen`); also the places, the two areas' tabs, the roads and the redirects
(`/settings/assistants` → `/pipeline`). Every field is fixed or layerable (an overlay may change only
the words and the arrangement, for issue #27). `App.tsx` builds one route per address from it (a data router, `createBrowserRouter`, since the walk round of 2026-10-30, so `shell/leaveGuard.ts` can hold any move away from a page with unsaved edits); the
top bar, the area tabs, the back links (`backTrail.ts`), the assistants' navigation
(`agentNavigation.ts`), `useScreen` and the address helpers (`bankData.ts`, `workData.ts`, through
`hrefFor`) read it. `tests/test_page_registry.py` ties it to the views, `show_page`, the "Sees:"
words and the next steps. **The places:** the bank's name (its Overview, since 2026-11-09; ▾ beside it lists the banks) · Questions · In progress · Issues (your work; In progress and Issues were To do's two tabs until 2026-11-09, the Moodle place went the same day), then, after a thin
line, ? (the map) and Settings (the gear, on every server), whose menu opens the Pipeline (Assistants, For experts; it left the bar 2026-11-11). Each basic page's states and next steps are in `next/<page>.json` (since 2026-10-30, all of them), with buttons from `next/actions.json`'s verbs, drawn by `NextSteps`: the steps in the page's head, or a Next bar ("Done. …") once something ended. One filled button per state, at most; the expert pages (Pipeline, Instructions, Reference pages, Rules, Settings) have no ending, only their back link.

| Page (place) | Route | What you do | Server calls | Starts |
|---|---|---|---|---|
| Home | `/` | goes to the Overview of the last bank you opened (`lastBank()`, kept in the browser), else the first; to `/setup/github` on first desktop run | `/api/banks`, `/api/settings` | — |
| Setup | `/setup/:step` | github → banks → ai → ready; Ready shows the map (the same as ?) and a Next bar whose filled step follows the AI choice (Write it with the AI only with a key saved and the AI chosen, else Write it myself; each marks Setup done and opens New question with `?way=`); outside the desktop app it says it is part of the desktop app, with Go to your questions, and shows no steps | `/api/settings/*`, `POST /setup/done` | — |
| Settings (gear) | `/settings/:section` | three groups: Basics (AI keys, Banks, GitHub, Moodle), Yours (Display, Language), For experts (Assistants, STACK, Reports, Question defaults, This computer: the menu's own order, `MENU_ORDER`); `assistants` is a menu entry that links to the Pipeline itself (`ELSEWHERE`), and its address redirects there; Settings › Moodle is a list of Moodles, a name and an import page each, the first used first (`agents/moodle_sites.py`, `moodles.json`; the older `MOODLE_IMPORT_URL` is the list until one is saved), says where its links are used, and a save makes the next Download for Moodle read the new list; This computer says whether this is the newest version (`VersionLine`, #57); outside the desktop app "Settings live in the desktop app." with Go to your questions | `/api/settings/*` | — |
| Overview | `/banks/:bank` | what choosing a bank opens (the switcher, from any page, and `/`): the head (layout, started, people this year, On GitHub ↗; See the questions filled, Download for Moodle, Quizzes, Your materials; on an empty bank the two roads); four figures (questions, versions, drafts open, changes this year); About this bank, the bank's README.md as Markdown (`components/Markdown.tsx`, React elements only), Edit and Save; Questions by category (a bar per top category, a link into the list); Activity, a year's calendar of changes on main; Latest changes; People | `/questions`, `GET /overview`, `PUT /description` | one commit to main (the README), as the person, refused over a newer one |
| Questions | `/banks/:bank/questions` | **Waiting for you** on top (`work/WaitingForYou.tsx`: at most 2 lines, several of one kind as one ("3 batches are paused", See them), the first filled unless something is ticked, then "See all n in In progress"; nothing when nothing waits; drawn beside the list, never holding it up; it is what makes In progress's number appear); questions by category, a closed category showing its count and first two titles; a Status column (its review, Reviewed / Changed since review / Never reviewed, `components/ReviewBadge.tsx`, #28; Draft open, a link to the draft; the version count); search; Your materials in the head; **an empty bank**: a start card (Write it with the AI, filled only with an AI key; Write it myself; Tell the chat what you need, which puts the cursor in the chat, or, while a conversation about another question is running or waiting for you, says so under the card with Open it, since the polish of 2026-10-31); the list's column and search say "ID number"; **ticked questions**: a bar with Download for Moodle (one file), Make a quiz from these (`/new-quiz?questions=`, the paths comma-joined), Move to…, Delete… | `/questions`, `/refresh`, `/ready` (from the shell, on every page), `/manage/check`, `/manage/apply`, `/moodle-export`, `/drafts`, `/requests` | one PR per change, merged at once |
| Question (Questions) | `/banks/:bank/questions/*` (`?v=draft`: its open draft) | one state per view (`next/question.json`): in the bank, Edit (filled), Change with the AI, Download for Moodle, Mark as reviewed while that version isn't (#28, `POST /review`, one commit to main as the person, refused for a version the page didn't show); an older version, Edit; a draft open, See the draft; on a draft, its road and Add to bank (it asks only when the draft closes an issue or someone else is on it), then a Next bar with Download for Moodle; a draft holding only its plan, "Only the plan so far", Carry on with the AI and Write it myself, and no preview is asked for (the drafts list is read first, kept 5 s); the version picker; "…": Its plan, Move to…, Delete… | `/versions`, `POST /api/sittings/{id}/preview` with `prepare` (the version on the sitting, prepared and its first variant rendered, in one request, since 2026-11-10), `/question-requests`, `/drafts`, `/drafts/merge`, `/drafts/continue` | — |
| Editor (Questions) | `/banks/:bank/edit/*`, `/new/write` | edit by hand, Moodle's sections unchanged; **Add to bank** (the shared `AddToBank`) is the head's one filled button, off with its reason in words while it can't add (no question text, it doesn't build, STACK's check failed, nothing changed); one click adds, asking again only to say the draft closes an issue or someone else is on it, or that `ta1` is defined nowhere; then a Next bar: Download for Moodle, back where you came from, Open it in your bank, Write another; a blank form opens calm (Question variables, Question text, the input and node 1 open, nothing red, and no build chip until the first edit or Check with STACK); an older version opened unchanged (`?v=1`) has no Download for Moodle (it would hand over the older one while the bank holds the newer): Add to bank puts it back, or Open it in your bank (state `older`); the chat starts as a 48 px rail here and on the blank form (who, Chat, a dot, "Waiting for you" in words; one click opens it with the cursor in its box, its X, "Narrow the chat", folds it back; the choice kept in the browser, `chat-open-on-editor`), so the form keeps about 730 px at 1440; errors name the parts as the form does ("Node 1 of potential response tree prt1", `editor/words.ts`); Done editing and the leave dialog step back where you came from; Save draft and Check with STACK stay the form's own tools | `/records/{seq}/fields`, `/blank`, `/edits/build\|validate\|save\|add\|export`, `/api/forms/prt\|keyed`, `/drafts` | branch + PR on save |
| Plan (Questions) | `/banks/:bank/plan/*?branch=` | edit the plan file; no plan → Plan it with the AI; on a draft → Build it with the AI (also in the Next bar after Save); in the bank → Change with the AI; a Planner of this chat already on the draft → back to its page (starting a second would stop it); Keep mine / Take the Planner's; Done is the back link | `GET/PUT /api/banks/{b}/plan` | draft branch; a **Planner sitting** through `drafts/continue` |
| New question (Questions) | `/banks/:bank/new` | the road from `?way=` (`ai`, `write`), else from whether an AI key is set up; without a key the AI road says why it can't start; `?change=` is Change with the AI (a fresh draft on a question already in the bank, its title "Changing: …"); `?material=` picks a material; the category starts at the last one a new question was started in, in this bank (`work/newCategory.ts`, kept in the browser; also the issue's Start dialog); Your materials in the head; one line when starting ends a chat, and Start waits while the chat's assistant works | `POST /api/new-question` (with `change_path`), `/api/transcribe` | **Planner sitting** (no Concierge) |
| Writing with the AI (Questions) | `/banks/:bank/ai/:sitting` | its state from the sitting (`next/conversation.json`): the Planner reading; the Planner asking (the page says "Answer in the chat beside this page" and puts the cursor there, nothing filled); the plan ready (Build it on the plan card, the chat's own hidden); building; the review (one filled button, Add to bank; each answer to confirm asked in plain words, "Should this answer get full marks?", with the test and PRT names under Details; while the Planner is still reviewing, "You can confirm {n} beside this page now", `review_reading_answers`); the plan card folded like the preview's folds, "The plan · N sections", and Edit the plan only there, not again in the chat beside it; every ending a Next bar (Download for Moodle after Add; Carry on with the AI after Keep, a stop or a crash); its title the question's name, or "Changing: …"; the origin line (New question, issue #N, a draft carried on, the chat); opened in a fresh tab it finds its conversation | plan, refresh, preview, sitting commands, `/drafts/continue`, `/api/conversations` | — |
| Your materials (Questions) | `/banks/:bank/materials` | add, remove, read, search files; after an add, a Next bar: Write it with the AI, the file already picked | `/materials`, `/text`, `/search` | billed call per image |
| Moodle (were Quizzes, renamed 2026-10-30; addresses unchanged) | `/banks/:bank/quizzes` | Download for Moodle with a category menu ("All questions (n)" first, subcategories included), the plain line that the app doesn't connect to Moodle, the import page's link (or Set your import page, desktop only), "tick them on Questions" for some; then the quizzes and New quiz. A gitsync bank: it says it is linked to Moodle, and its download isn't filled (a second import would duplicate). An empty bank: New question | `/moodle-export`, `GET /api/moodle`, `/quizzes` | — |
| A quiz (Moodle) | `/banks/:bank/quizzes/:quiz` | one filled button per state (`next/quiz.json`): a draft, or changes in a draft to a quiz in the bank (`on_main`), Add to bank; in the bank, Download for Moodle, whose dialog gives the two numbered steps (Moodle can't import a quiz) and Download the steps; problems, Edit; Next bars after the editor's save and after Add; its files under Details | `/quizzes/{stem}`, `/quizzes/{stem}/export?part=xml\|steps`, `/drafts/merge` | — |
| Quiz editor (Moodle) | `/banks/:bank/quizzes/:quiz/edit`, `/banks/:bank/new-quiz` | Moodle's Questions page then its settings form; starts with ticked questions (`?questions=`, comma-joined or repeated); the picker ticks several; each slot shows its category; a random pick counts subcategories ("a / b"); Cancel and the back link go where you came from; a save is the quiz's draft, as the chat's | `/quiz-form`, POST `/quizzes`, PUT `/quizzes/{stem}` | — |
| Rules (a Pipeline tab) | `/banks/:bank/rules?layer=` | my rules, this bank's rules (proposed, then Accept the change; "Waiting for review · Your proposal · On GitHub"), the order of layers; no "This issue" tab (`?layer=request` opens My rules, `?layer=everyone` Instructions) | `/rules*`, `/api/rules/order` | PR for bank rules |
| In progress | `/banks/:bank/drafts` | Waiting for you first (`WorkCard`s, the first filled); the question this chat writes with the AI; the batches still going; the drafts, yours first, each with its steps in words (a written question: See it, Add to bank; only a plan: See it, Carry on with the AI; a quiz: Open the quiz, Add to bank; nothing yet: See it; a draft whose card is in Waiting for you says "Waiting for you, above" instead of that step, keeping Add to bank and the toggle), who is on it, its issue, when last saved, a small On GitHub link, I'm working on it; Add to bank says which issue it closes and who else is on it, a refusal shows in its row; a Next bar after an add (Download for Moodle, Open it or Open the quiz); New question filled when nothing waits | `/drafts`, `/batches`, `/drafts/assign`, `/drafts/merge`, `/drafts/continue` | merges the PR |
| Issues (were Requests, renamed 2026-10-23; addresses unchanged) | `/banks/:bank/requests` | the bank's GitHub issues, yours first; New issue filled in the head; each row one start: Open the batch, Open the issue, Run as a batch (two or more open sub-issues: one click makes the batch, which only reads the issue, and opens it on "Start with N questions"), Start working on this | `requests_routes` | — |
| An issue (Issues) | `/banks/:bank/requests/:n` | the head's steps (`next/request.json`): Start working on this, Run as a batch, Open the batch, See the draft; `?start=1` opens the Start dialog once, then leaves the address; its drafts open as drafts, with Add to bank and a Next bar (none open: "No open drafts", since a question made for it may already be in the bank); the Start dialog checks for an AI key first, its picker is searchable with each question's category, and it preselects a question only when the issue names one (the #35 slot, also in New issue: shows nothing until #35 lands) | `requests_routes` | **Planner sitting** or the Editor |
| Batch for issue #n (Issues) | `/banks/:bank/requests/:n/batch` | an issue run as a batch (session 5): its questions with each one's stage, time in it, what its Planner is doing now (read every 2 s), Start now for one waiting for the plan it follows (`/stop-waiting`), Abandon the batch (`/abandon`: every Planner stops; ticks for deleting the drafts and closing the issues), its draft On GitHub and a way into its Planner conversation; no costs and no spending cap; one filled button per state (Start with N questions, Approve all plans, …); Resume after a restart, the Coordinator's suggested changes with Send to its Planner and Send all, Build the rest anyway, Hand back; Add to bank again (`AddToBank`); a done batch's Next bar: Download all for Moodle, Make a quiz from these, Back to issue; a line saying whether the orchestrator's cross-check of the final reviews waits, ran or will run again; the tab's chat in its column; it checks the bank's batch list before asking for a batch | `/requests/{n}/batch` and its actions (`batch_routes.py`), `/batches` | a **Planner sitting** per question; an **orchestrator sitting** on Talk |
| Instructions (a Pipeline tab; was Agents; Reference pages are `?agent=documentation`, their own tab) | `/agents?agent=&part=` | every assistant in one table with its role line; its switch, model and effort shown read-only (changed on its Pipeline box); a name opens its instruction parts, your copies, each changed part marked by `DefaultChip` (Back to default); Reference pages' "Find a page" matches a page's title (a cheat-sheet's `title:`, a page's first heading, an example's name; `reference_files.title_of`) or its path; a link to Rules in the last bank opened | `/api/agents`, `/api/agents/{a}/part`, `/api/reference*`, `/api/settings/assistants` | — |
| Pipeline | `/pipeline` (top bar, after the line) | a tab per pipeline (ours first, `?view=<name>`; the one in use marked; Use this one in the desktop app, `PUT /api/settings/pipeline`, `PIPELINE` in settings.env; since 2026-11-09); the assistants as boxes, the arrows of who hands what to whom (`hands_to` in each `agent.json`; "The arrows can't be changed yet"); the one place an assistant's switch, model and effort are changed (desktop app); a box off its recommended model or effort carries `DefaultChip` ("Your choice", Back to default); a name opens its instructions; How it works under the graph: how the pipeline plans and builds, step by step (`agents/pipelines.py`'s `BLOCK_WORDS`, settings filled in) and the code tools it turns on; folded under them, For all assistants: prompt caching, Back to recommended, the batch limits | `/api/agents` (with `pipelines`), `/api/settings/assistants`, `/api/settings/pipeline` | — |
| Design | `/design` | the design system | — | — |

**Shared parts:**
- **Shell** (`shell/`):
  - `AppShell.tsx`: the top bar, drawn from the page list (since 2026-10-30): the bank switcher (it keeps the place: Issues in one bank opens Issues in the other); the four places Questions · In progress · Issues · Moodle, the current one marked on every page (In progress's number: what waits for you, from `work/waiting.ts`, shown once Questions or In progress has worked it out); the bank's name whole up to about 24 characters; a run pill in a few words on one line ("Building, round 2", "Planner reviewing the draft", "Review ready"; since the polish of 2026-10-31, `pillWords`), the server's full status line on hover and in its accessible name, with Stop, or Finish later (asks once) while it waits for you (a click opens the page the work is on and the chat: the batch's page while the orchestrator talks, the question's while a Planner works; since 2026-10-28); Chat; + New question, the bar's only filled button; after a thin line, "0.2.2 is out · Get it ↗ · ×" while a newer release is on the Releases page (`NewVersion.tsx`, desktop only, closed per version in localStorage; the server's `GET /api/settings/update`, `webapp/server/update_check.py`, asks Forgejo's public Releases once, then at most once a day, an hour after a failure; #57), ? (the map) and the gear (on every server; lit on the Pipeline's pages too, which its menu opens). Outside a bank, the places use the last bank opened. Below the bar, on the Pipeline's pages, the area's tabs (`AreaTabs.tsx`; a back link counts an area's tabs as one page);
  - `pages.ts`: `pageAt`, `labelFor`, `hrefFor`, `navFor`, `areaOf`, `lastBank`/`rememberBank`, the overlay that may change only layerable fields; in development it stops on a page, state or verb the lists don't have;
  - `Keep.tsx`: keeps the chat and preview alive across pages, or moves them to their own windows;
  - `leaveGuard.ts` with `LeaveDialog.tsx` (since the walk round of 2026-10-30): a page with unsaved edits (the editor, the plan, Instructions and Reference pages, Rules, the quiz editor) asks before any move away inside the app, with react-router's `useBlocker`; closing the tab stays the browser's own question;
  - `components/ResizeHandle.tsx`: the chat's and the editor preview's widths, dragged or by keys, remembered in the browser;
  - `Overview.tsx` (?, the map of the app: the places with their one-line descriptions from the page list, once on the first bank page, never over Setup; Setup's Ready step shows it too), `backTrail.ts`;
  - `agentNavigation.ts`: an agent's `show_page` record becomes a navigation, each address through `hrefFor`; `settings` + `assistants` opens the Pipeline; its `useFollowBankChanges` reads the bank again, on the server and the page, after an assistant's move (`bank_changed`) or a draft's merge (`pr_merged`, since 2026-10-31), whatever page is shown;
  - `WordHints.tsx` (since 2026-10-31): the pointer resting on a word that stands alone (a button, label, heading or tab) shows one line about it, from `hints.json` or, for an assistant's name, its agent.json role;
  - `chat/useChat.ts`'s `useScreen` sends the page's place and name from the list with what is on screen (`place`, `label`), so the "Sees:" line and the assistants use the bar's words.
  - `work/workData.ts`: the bank's issues and drafts, shown at once from what was kept and read from GitHub again each time a page shows them (since 2026-10-28; kept 5 s); Read the bank again forgets them too.
- **The restructure's shared parts** (since 2026-10-30, `docs/ui_restructure.md` 6.1):
  - `components/NextSteps.tsx` with `components/nextActions.ts` and `next/actions.json`: a page's state drawn from `next/<page>.json`, as steps in the page head or a Next bar ("Done.", or a state's own `lead` and `tone`: "Stopped.", "Something went wrong."), its buttons from about 30 verbs, one name per act. Every basic page uses it; so do the chat's endings (`next/chat.json`) and the Waiting box (`next/waiting.json`);
  - `work/AddToBank.tsx`: the one button that puts work in the bank: a question's draft, the editor's question, the review's, In progress's drafts and quiz drafts, an issue's drafts, a quiz, a batch row. It asks a second time only when it has something to say (an issue it closes, someone else on it, a warning) and lists a quiz check's problems. When the server refuses because the question's own tests fail on what would go in (`agents/own_tests.py`, since 2026-11-02), it lists them with **Add anyway** (`offersAnyway`; the review's refusal comes back whole through the conversation's `command`). `MergeDraft` is gone;
  - `moodle/MoodleDownload.tsx`: Download for Moodle for ticked questions, a category, the editor's question or a quiz, then the import line and the import page (`GET /api/moodle`, read once per page load; Settings › Moodle's save forgets it, `forgetMoodleView`);
  - `work/waiting.ts` (`useWaiting`, `useWaitingCount`), `work/WorkCard.tsx`, `work/WaitingForYou.tsx`, `work/carryOn.ts` (Carry on with the AI: `POST /drafts/continue`): the Waiting lines (a review ready, a batch to look at, your drafts, an issue assigned to you, your quiz drafts), on Questions and In progress, and the In progress number;
  - `work/todo.tsx`: In progress's and Issues' helpers: the draft that holds a question (`findDraft`) and what Add to bank says about it (`draftConfirm`, also read by the question page and the editor), Make a quiz from these (`newQuizHref`), the #35 slot (`issueQuestions`);
  - `components/DefaultChip.tsx` (yours against the default: a Pipeline box, an instruction part, a reference page), `work/parts.tsx`'s `OnGitHub`;
  - `chat/aiParts.tsx`: whether writing with the AI can start (`useAiReady`, the one rule every page and the chat use), Build it, Carry on with the AI; `chat/chatWindow.tsx`'s `useCompose` (show the chat and put the cursor in its box, the Past conversations list stepping aside: the empty bank's "Tell the chat what you need", the top bar's Chat, the run pill and the editor's rail; for "this page", the default, it refuses while a live conversation is about another question and answers why in words, `"Your question in <bank> is waiting for you."`; the run pill, Chat and the rail ask for "its conversation");
  - `editor/words.ts` (the server's errors in the form's words; the question-text test the server uses), `moodle/justSaved.ts` (the quiz editor's "just saved", in memory so a reload doesn't repeat it).
- **Chat** (`chat/`):
  - one conversation per tab (`ChatProvider`, `ChatDock`); a tab with none remembered (the app just opened) starts with an empty chat, unless one is running (the past conversations are under "…", since 2026-10-31); New chat is a button in the panel's head, and only there; the assistant's role line under its name; a Planner taking a question is one line, "Writing … with the Planner · Open its page" (the screen doesn't move); a plan in a Planner's message is folded into a short card; beside any page but the question's own, the last question's next steps (`next/chat.json`); "Ended when you started a new question" when the app stopped a sitting; what a conversation is about (`chat/subject.ts`, since the polish of 2026-10-31): its newest sitting's question, else the bank its last message was sent from; one that has ended doesn't follow you onto a page about something else (a new question, another bank, another question's page, editor or plan, another sitting's AI page): the dock starts fresh there under a Concierge head, and the ended one stays in Past conversations; one opened from Past conversations or used on that page stays; a live one follows, its head saying "About: <question>, <bank>" beside a page about something else; the dock is a narrow rail until opened (`ChatRail`) on every page but the AI page, a plan and a batch (`FULL_PAGES` in `ChatProvider`; the editor's since 2026-10-30, every other page's since 2026-10-31); opened in full, it stays so for the rest of that sitting of the app (sessionStorage);
  - a message with no live sitting starts a **Concierge sitting**;
  - `ChatPanel` sends commands to `/api/sittings/{id}/commands`: reply, build, continue, stop, mark (a qtest mark, or with `finding` the person's verdict on a student's finding, overruling the Planner's: the review card lists the findings, since 2026-10-22), decide (add / keep / discard), note (while a build runs, the message box sends a note to the AI author or the Planner; the build card lists the notes and whether each was read);
  - also undo for rules and instructions, and filing or closing a report;
  - `conversation.tsx` holds the EventSource.
- **Preview** (`preview/StudentPreview.tsx`): its bar says what it shows (a draft, your edit, the bank's version); a sandboxed iframe (`public/preview/frame.html`) that talks to the page by postMessage, and typesets a hidden formula at load so MathJax's parts are fetched before the first question arrives; while it typesets, the skeleton covers it and the frame stays visible (Chromium slows a hidden frame's timers to one a second: 10-15 s a question in the desktop app, until 2026-11-11); the page calls `/api/preview/render|validate|grade`. What it keeps for the run (`preview/previewMemory.ts`): renders by preview id, variant and language (not those naming plots or widgets), each version's prepared preview by commit, and the variant last shown; a question's version list is a stand-in kept beside the bank's list (`bankData.ts`, forgotten with it). A question opened before shows from these at once while its page reads and opens it again. **Got ready ahead** (`preview/readyQueue.ts`, mounted by the shell on every page as `GetReady`): while the pages wait on nothing, `POST /api/banks/{bank}/ready` a few questions at a time (their versions, prepared preview and first render; `preview.py`'s `make_ready`, one request and one STACK call at a time), the current category first (the question on screen's, else the one last opened in the list), then the rest of the bank only when STACK is on this machine; so a question never opened shows at once too. The shell also draws a blank preview off screen at start (`KeepWarm`), so its frame and MathJax are loaded before the first question. The server keeps STACK's renders on disk too (`preview.py`'s `PreviewStore`; the desktop app's `previews` folder), so they outlive a restart.
- **Sitting** (`sitting.tsx`): one free sitting per tab, made on load, used for previews and hand edits.

## Web app: server (`webapp/server/`, FastAPI, 105 routes)

| Module | Routes | Does | Calls |
|---|---|---|---|
| `app.py` | 50 | `create_app`, `guard`; `/api/me`; sittings (create, list, state, start, commands, `/events` SSE, blank, records, preview, edits); new question; transcribe; materials; rules + undo; agents' parts; reference pages; reports; banks; quizzes (list, one (with `on_main`: the bank has it, so its draft holds changes; since 2026-10-30), export, form, make, change) | `app_service`, `editor_store`, `human_edit`, `moodle_export`, `display_projection`, `new_question`, `attachments`, `materials`, `rules`, `definitions`, `instructions_tool`, `reference_files`, `reporting`, `question_banks`, `quiz` |
| `run_host.py` | — | `InProcessRunHost`: each sitting is a thread job wrapping `AgentRun`; states created → working ⇄ waiting_for_user → finished / stopped / crashed; commands carry a client_id so a retry is applied once; `note` only while a build runs, into the run's `NoteBox` (`AgentRun.post_note`), never through the reply queue; `post_note` for the orchestrator, with no phase check; `message_from` (session 5): the orchestrator's words to a Planner, a marked message when it waits, a note when it works; a first message from the orchestrator (`start(first_sender=…)`); each sitting counts the person's own commands (`person_commands`) | `interface_decision`, `run_status`, `ui_bridge`, `navigation_request`, `agent_notes` |
| `conversations.py` | 6 | a conversation = a list of sittings on disk (`experiments/webapp_conversations` in dev); `/messages` replies or starts a Concierge sitting; `/screen` note; the list names each conversation's sittings (a question's page in a fresh tab finds its conversation), and a sitting the app stopped because a new question started is marked `replaced` ("Ended when you started a new question"; since 2026-10-30) | `app_service.screen_note` |
| `plan_routes.py` | 2 | GET/PUT of the plan file | `question_bank`, `human_edit.open_session_for_save`, `question_plan` |
| `bank_admin_routes.py` | 2 | moving and deleting questions by hand: check (what would change, what is refused and why), apply (one commit as the person on a `bank-edit/` branch, its PR merged at once; refused for a question with an open draft or a draft just started (`bank_admin.in_progress`, shared with the Concierge), in a fixed slot of a quiz or an open quiz draft, or leaving a random pick short; a move refused in a gitsync bank) | `bank_admin`, `quiz`, `question_bank` |
| `editor.py` | 2 | PRT and INPUT/QTEST forms | `prt_form`, `keyed_form`, `prt_qtest_format` |
| `preview.py` | 7 | STACK-API proxy (prepare, render, validate, grade, plots) + `/stackjs`; this machine only; `open_for_preview`, prepare and the first render in one, for the sitting's preview route (2026-11-10) | `preview_service`, `stack_api_client` |
| `requests_routes.py` | 13 | issues and PRs (each draft with its `author`, what it `holds`: questions, plan, quiz, rules, and a quiz draft's `quiz` file name, since 2026-10-30; an issue's drafts carry the same, with the issues they name; each draft's details kept under its commit and main's, one reading per bank at a time, since 2026-11-10: `bank_requests._draft_details`); start; plan and `drafts/continue` (one helper: a Planner sitting through `new_question_pipeline` with `resume_branch`, the issue's text or "Carry on with this draft: {name}." first; refused without an AI key, or while another conversation works on the draft); assign; merge a draft (STACK check first; a quiz draft after the quiz's own check; refused while a live sitting is on its branch, for a draft holding only a plan or nothing yet, for a rules draft, and for a question with no text) | `bank_requests` |
| `moodle_routes.py` | 2 | since 2026-10-30: `GET /api/moodle` (the import page, and whether it can be set here: desktop only); `POST /api/banks/{b}/moodle-export` (ticked paths, or a category with its subcategories, or all, optionally as on a draft: one import-safe Moodle XML file, its categories kept) | `moodle_export`, `question_bank` |
| `batch_routes.py` | 11 | a request run as a batch (session 5): the batch, make, start, approve, release, resume, hand-back, send-suggestions, stop-waiting, abandon, talk; the bank's batches. `RunHostPlanners`: agents/batch.py's `PlannerHost` over the run host (`stop_planner`: the person's Stop; each question's Planner a sitting, its first message from the orchestrator, `use_run` entered on its thread); `notice_batches_after_a_restart` at start-up; `tell_orchestrator`: the cross-check as a turn in the orchestrator's open chat, only while it waits for the person (`AgentRun.tell_from_the_code`, a `batch_cross_check` status line) | `batch`, `orchestrator`, `run_host`, `conversations` |
| `settings.py` | 26 | desktop only: keys (Windows Credential Manager through keyring), GitHub sign-in (`gh auth login --web`), banks (clone or create jobs, polled), STACK, assistants, a batch's limits (`PUT /batches`) (every registered agent, `agents/agent_registry.py`; an `enabled` map for the switchable ones, the older `author_enabled` still read; `save_enabled`: an agent's `switch_assistant` saves there), Moodle, reports, setup done, computer report | `agent_registry`, `agent_settings`, `model_registry`, `question_banks`, `reporting` |
| `desktop.py` | 1 | desktop mode: port and secret cookie per launch (401 / 403), serves `web/dist`, bundled git and gh, mounts settings | — |
| `log_folder.py` | — | moves every log into one folder | — |
| `foundations.py` | — | one local account (GitHub as a linked identity), one workspace; `may()` lets any member do anything (the action is kept for future roles) | — |
| `standin.py`, `scripted_sitting.py` | — | browser tests: throwaway banks, fake STACK-API and GitHub, replayed conversations through the real pipeline; a scripted orchestrator that reads the batch with its real tool (session 5); the students get no backend there | `replay_backend` |

**Live updates:**
- SSE from `GET /api/sittings/{id}/events`, blocking on `event_stream.wait_for_news`;
- resumable with `Last-Event-ID`; `live_thinking` events carry no id; `retry` is 1000 ms; 204 means the sitting is over;
- settings jobs and GitHub sign-in are polled;
- there are no websockets.

**Access:**
- every route goes through `guard` → `require` → `may`;
- a middleware returns 403 to a non-local origin;
- desktop mode adds the cookie;
- no login screen yet. Unclear: any check beyond the origin on the plain dev server.

## The app's documentation (`documentation/`, since 2026-11-04, issue #47)

- **Source:** `documentation/docs/`, Open App Builder's layout: `mkdocs.yml` (settings, the menu split by reader), a page per `pages.json` page (`docs/pages/<id>.md`), tasks, concepts, a glossary whose first list `tools/build_docs.py` makes from `shell/hints.json`. Screenshots by `tools/docs_screenshots.py` on the stand-in (Settings, Setup and the Pipeline's boxes with the desktop's answers faked in the browser).
- **Three readers:** the site (`tools/build_docs.py`: Zensical, strict, into `documentation/site/`, untracked; `.github/workflows/documentation.yml` builds it on every PR, not published); the app (`app.py` mounts it at `/help/`, read as it is now, "not built yet" until it is; the ? map's **Help for this page** opens `/help/pages/<id>/`, `shell/Overview.tsx`); the assistants (`agents/app_docs.py`'s `read_app_docs`, through `reference_files`' folder `app`, so Reference pages lists them and a person's copy counts).
- **Kept true:** `tests/test_documentation.py` (every listed page has its page, menu and files agree, links, pictures, anchors, STACK links with a local copy, glossary current, every verb in use named).
- **Desktop:** `packaging/build_app.py` builds it before the server; `runtime_files.py` bundles `documentation/docs`, `mkdocs.yml` and `site`.

## Streamlit dev UI (`ui/`)

`ui/app.py` only draws; `agents/app_service.py` does the work. It opens with no agent running, so nothing is billed until "Start with Concierge/Planner".

The parts of the page:
- **Navigation row** (`navigation_row.py`, `navigation_sync.py`): bank, question and version; "Talking to / Switch" Concierge ↔ Planner. A pick reaches the agent as a machine-written message.
- **Chat** (`chat_panel.py`): the transcript, the thinking in progress, the reply box, Start / Stop / Continue.
- **Edit by hand** (`editor_panel.py`, `editor_store.py`, `keyed_section_editor.py`, `prt_editor.py`, `editor_highlight.py`, `live_typing.py`; `editor_autocommit.py` is switched off): a box per section, and Save as commit / Save & tell Planner / Save & start Planner.
- **Live preview** (`preview_panel.py`, `interactive_preview.py`): an iframe whose browser JS calls the STACK-API directly (`preview_assets/stackjsvle.js`, `stackapicalls.js`).
- **Technical info** (`technical_info.py`): Moodle-style; Python calls `/render` and `/grade` while the section is open.
- **Settings sidebar** (`settings_sidebar.py`): model, effort, on/off for each switchable agent (the Author and the two students), cache.
- **Plumbing:** `tab_state.py` keeps one `Session` per tab, logging to `experiments/ui_sessions/<ts>_<id>.jsonl`; `session_watch.py` is a 1-second timer that reruns or pokes a panel.

Replies reach the pipeline through `agents/ui_bridge.py` (an in-memory queue in place of `input()`). Output is read from the session's event stream.

## Materials (`agents/materials.py`)

- **Shared:** in the bank's `materials/` on main; adding one is a commit pushed to main (`bank.write`).
- **Private:** in `MATERIALS_DIR` (`materials_private/`, or `materials` in the desktop data folder); they show in every bank.
- **Formats:** pdf (page by page), docx, txt, md and tex (pages of ~4000 characters), and images. An image is transcribed once, with a billed call, and the text is kept as `<file>.txt`. Files can be up to 25 MB.
- **Search:** keyword only, case and accents folded, counted per page.
- **Who reads them (since 2026-10-23):** the Concierge, the orchestrator, the Planner and the Author, each with `read_material` and `search_materials`. The orchestrator's and the Planner's openings and the Author's reference tail name them (`names_line`: names only, no git fetch). A message or a new-question description can point at a material.

## Issues as the agents read them (`agents/issue_context.py`, `agents/issue_images.py`, since 2026-10-23)

- **Every reader** (the Planner's forced block, `read_issue` for the Planner, the Author and the orchestrator, the Concierge's `view_issue`, the orchestrator's opening) goes through `readable_text`: the text, then the newest 20 comments (`MAX_COMMENTS`).
- **Images attached on GitHub** (`![..](..)` or `<img>` in the text or a comment) are read into text by the chat's reader, a billed call per image, once: kept in `ISSUE_IMAGES_DIR` (`experiments/issue_images/`, or `issue_images` in the desktop data folder) by the image's address. A private repo's image is downloaded from the signed address in GitHub's HTML of the issue (`gh api`, full+json). A GIF, a WebP or a big photo is converted with Pillow; an image that can't be read becomes a line saying so.

## Quizzes (`agents/quiz.py`, since 2026-10-22)

A quiz is an ordered set of a bank's questions with its Moodle settings (issue #8; research in `docs/webapp/research_quizzes.md`).

- **Two files**, in the quiz's own folder `quizzes/<stem>/` at the bank's root:
  - `<stem>_quiz.json`: qbank_gitsync's quiz file, in its upstream schema exactly (checked against gitsync at `70a48fc`): `quiz`, `sections`, `questions`, `feedback`, and not one key more (gitsync sends every key of `quiz` to Moodle, which refuses an unknown one). `<stem>` is gitsync's own name for the file (`quiz_stem`, from `get_quiz_structure_path`);
  - `<stem>_quiz_settings.json`: ours, Moodle's own field names (`preferredbehaviour`, `attempts`, `grademethod`, `review*` as four named boxes each…), Moodle's site defaults when unset, and the random "pick N from a category" slots (`randomslots`), which gitsync can't carry.
- **Slots** are numbered across the whole quiz: a fixed question's slot is in the gitsync file, a random pick of N takes N slots from its `slot`. Together they run 1..N with no gap.
- **The bank layouts** (every read and write takes `layout`): the same `quizzes/` folder in both; a question is named as gitsync's manifest names it, from the repo root with a leading "/": `/top/<category>/<file>.xml` in a gitsync bank (so `importquiztomoodle -d quizzes/<stem> -p <the bank's manifest>` imports it, one quiz at a time), `/questions/...` in a native one. A `quizfilepath` (a question in the quiz's own folder, only in a file gitsync exported) is read and checked too. gitsync's whole-course layout is deferred.
- **The check** (`quiz_problems`, a quiz in, problems out): every question on the bank's main and once only; slots 1..N; pages from 1, up by one at most; sections from slot 1, in order; enough questions in each random pick's category besides the quiz's fixed ones; settings Moodle's form offers; feedback bands not overlapping.
- **Changes** go through a draft branch per quiz (`quiz-edit/<stem>`, plus a short hash when the stem isn't plain) and its PR, opened by `save_quiz_draft` from a scratch clone, as the person; the quiz is in the bank once someone merges it. No issue is filed for a quiz.
- **Export** (`build_quiz_export`): one Moodle XML of the fixed questions and every question a random pick can draw, each in a category named after the quiz plus its bank category (`$course$/top/<quiz>/<category>`), made import-safe (`make_import_safe`); and a step-by-step text (`quiz_checklist`): import, make the quiz, its settings in Moodle's own labels, then each slot (random picks as steps), page breaks, padlocks, section headings, and notes on the STACK traps (behaviour against review options, penalties, `attemptonlast`, gitsync's forced settings).
- **Who uses it:** the Concierge's four quiz tools (`pipeline_map.md`, A) and the web app's Quizzes pages. No editing screen yet (deferred).

## Batches (`agents/batch.py`, `agents/orchestrator.py`, since 2026-10-22, session 5)

A request with several questions, one Planner each (issue #15). The whole of it is in `pipeline_map.md`, A2. Around the pipeline:
- **On disk:** one JSON file per batch in `BATCHES_DIR` (`experiments/batches` for the dev server, `batches\` in the desktop data folder, the stand-in's own folder). A restart keeps the batch and pauses it until Resume.
- **The page** (`BatchPage.tsx`) reads the batch every 2 s while it runs (and while an abandoned batch still has GitHub work to do); everything on it comes from the server's `view()`. The chat is the tab's chat in the page's column, drawn once the chat is known (drawn in the same first commit as the shell's dock, the shell took it and parked it out of sight).
- **The chat** knows the orchestrator: its replies are its own bubbles (`transcript.ts`'s `Who`, violet ring), its words to a Planner show in that Planner's conversation as its own (`orchestrator_message`), its notes as "The orchestrator's note"; "batch_paused" is a red status line; "batch_cross_check" a plain one, before the orchestrator's report on the final reviews.
- **The Pipeline page** (Settings › Assistants until 2026-10-30): the orchestrator's on/off box; folded under For all assistants, Batches: questions at once.
- **The chat's live box** says who is working (the orchestrator as itself) and, while no thinking streams, the sitting's `activity` line: the tool under way, e.g. filing the issue on GitHub.

## Outside systems

- **GitHub** (gh + git with the person's login):
  - `question_bank.py`, `bank_requests.py`;
  - `rules.py` (bank-rules PRs, `gh api user`);
  - `reporting.py` (the project repo; STACK's tracker as drafts only);
  - `settings.py` (sign-in);
  - the desktop app ships MinGit and gh;
  - CI on GitHub Actions.
- **LLM providers:** Anthropic (`backend.py`), and xAI, DeepSeek, OpenRouter and self-hosted Qwen (`openai_backend.py`). The URLs are in `model_registry.py`.
- **STACK-API:**
  - local Docker (`stack-api/`, port 3080);
  - IDEMS hosted (`https://stackapi-1-43834256136.europe-west1.run.app`, the desktop default, `webapp/server/desktop.py`);
  - Edinburgh (`https://stack-api.maths.ed.ac.uk`, `settings.py`).
- **Windows Credential Manager:** AI keys, desktop and web server only.
- **Moodle:** by file only (`moodle_export.py` → `moodle_exports/`; a quiz's two files from `quiz.py`, the same folder or a download).
- **PreTeXt book repos:** only through the stackify-textbook skill.

## Folders not drawn

- `archive/`: finished research, read by nothing.
- `textbook-stack/`: the project-2 scripts.
- `experiments/`:
  - drafts;
  - `batches/` (session 5);
  - the CSV logs;
  - `author_bench/`, `review_bench/`;
  - `cassettes/` (including the 2026-10-20 q1/q2 × grok/opus/sonnet runs);
  - `ui_sessions/`, `webapp_conversations/`.
- Live-test turn folders: `live_test_turns*/`, `lt_*`, `lt2_*` (gitignored logs).
- `log/`: past months of the project log.
- `.claude/`:
  - `settings.json`: permissions, and the `full_suite_guard` hook;
  - `settings.local.json`: the `stack_docs_reminder` hook;
  - `commands/`: the two skills.
