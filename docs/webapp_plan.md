# The STACK question web app: the plan

**What this is.** The plan for turning today's agent pipeline into IDEMS's web app for writing and managing STACK
questions. Written for Michele; first version 2026-10-03, revised 2026-10-04 after his review, and 2026-10-06 to bring it up to date
before the build (the mockup's notes rounds, decision 47, the 2026-10-06 priorities; §0 is the builder's start). Made without
running the pipeline or any paid model call. The reasons behind it are in PROJECT_LOG.md (entries "Cleanup session 7"),
and Michele's review comments with the replies are kept in commit `1c914eb`.

**How to read it.** Everything here is a **recommendation** unless marked *(decided)*. Figures carry one tag:
- **measured**: counted in this repo's files or logs.
- **price page**: read on an official price page on 2026-10-03 (by the research notes, unless marked "re-checked").
- **estimate**: arithmetic or judgement.
- **UNVERIFIED**: nobody checked it; a lead, not a fact.
- **[LAWYER] / [ACCOUNTANT]**: ask a professional (IDEMS's) before relying on it.

Code is cited as `file:line` at master `460e403`. The detail is in about 30 files in `docs/webapp/`; its
[README](webapp/README.md) says what each holds and which wins where they differ. Where this plan and a detail file
disagree, this plan wins: the detail files were written before Michele's review.

---

## 0. Start here: briefing for the build *(added 2026-10-06)*

For whoever builds phase 0 and the first slice of phase 1, people or agents. Read, in this order: this section;
§1 (principles and decisions); §5 and §5.1 (architecture and the four foundations); §6 (the steps, the first slice,
PreTeXt); §3 and §3.7 (the screens, and the mockup as their reference); `docs/webapp/tech_plan.md` for the technical
detail (this plan wins where they differ); `CLAUDE.md` and `AUTHORING_RULES.md` (the house rules).

**The goal of this build.** Today's features, working in the new interface on Michele's machine: browse a bank,
preview, edit by hand, check with STACK, save, Add to bank, then the agents (plan, build, review) and mixing. Most of
this already works behind the dev UI; the job is a web layer on the existing service and the mockup's screens made
real. Not in this build: hosting, payments, Moodle sync (1b), and the features §1 lists as new (Materials, shared
requests and drafts, the quick change, the bank check), unless Michele adds them.

**Phase 0, concretely** *(trimmed by Michele, 2026-10-07: leaner, nothing built that phase 1 replaces)*.
- FastAPI over `agents/app_service.py` and `agents/event_stream.py`. **No throwaway page**: API tests prove phase 0,
  and the first React screen in phase 1 is the end-to-end proof.
- Out of `ui/` moves **only what the server needs now**, with Streamlit importing it from the new place: run status
  (`ui/run_status.py`), the editor store, the preview helpers. The rest of `tech_plan.md`'s list (the PRT form with
  `tree_dot()`, the INPUT/QTEST form model, `navigation_sync.py`, `technical_info`) moves when a screen needs it.
- The four foundations from the first line of code (§5.1), **minimal for one user**: one local account and one
  workspace in code, one permission check that says yes to members, runs as jobs with an id, a login model with
  GitHub as a linked identity. Nothing more until hosting.
- The "recorded conversation" is driven by the record-and-replay backend (`agents/replay_backend.py`), never a billed
  model (`tech_plan.md`, testing).
- Fixed now, each with its regression test: a reply queued with no open prompt (`agents/app_service.py:266-278`);
  the hand-edit save trusting folder paths from the page. The two worktree races in `agents/question_bank.py` wait
  for hosting (one user, one tab is the phase 0-1 setting). The typed reply passing as a navigation request goes with
  the typed commands (`tech_plan.md` §2.2 item 1).

**Still to decide at the start** (rec, if Michele doesn't mind): where the new code lives (rec: `webapp/server/` for
FastAPI, `webapp/web/` for React + TypeScript built with Vite, both documented in README with their run commands) and
the browser-test tool (rec: Playwright, which the mockup's tools already use).

**Rules that hold throughout.**
- No billed model call without Michele's go, each time; tests never bill (`tests/conftest.py`).
- New prompt lines are written with Michele (decision 8): flag them, don't draft them alone.
- Tests: `python tools/affected_tests.py --run` on every change; the full suite (`FULL_SUITE=1 python -m pytest -n
  auto -q`) when shared infrastructure changes and before a push. Streamlit, the terminal pipeline and the
  live-test skill keep working (§5).
- No issue, branch or PR on any bank or colleague's repo unless Michele asks; local work is free.
- Anything that weakens model- or repo-agnosticism is flagged before it is done.

**How to run the build** *(Michele, 2026-10-07, after the mockup session: faster and fewer tokens)*. The mockup's
alignment and review took about 7 hours and over 230 agents, mostly agents re-reading the same files and screenshots.
- Claude builds routine steps directly. Agents only for work that is truly parallel on separate folders (the server
  in `webapp/server/` and the pages in `webapp/web/`) and for a big independent review. Ultracode only when Michele
  asks for it.
- Fewer, bigger agents: one verifier per area or batch, never one per finding.
- Each agent gets a short brief naming the exact plan sections and files it needs, not "read the plan".
- Browser tests and screenshots at desktop width only, once at the end of a batch, not after every step.
- Mechanical steps (running tests, axe, contrast) on a lighter model or a low effort.
- Kept: one independent check per batch (on 2026-10-06 it found bugs the builders had missed), and the regression
  test with every fix.
- After each multi-agent run, report its wall-clock time and tokens.

**Order (Michele, 2026-10-06): the mockup first.** It is brought in line with this plan and reviewed by a multi-agent
workflow (`TODO.md`) before any real screen is built. Phase 0 is server-side and doesn't need it, so it may run
alongside (Michele's call at the start). Also wanted before the first slice (decision 45 is settled: one view, §3.1): the road bar for
questions written by hand, and a screenshot of his Moodle STACK edit form (section order and labels). Decided
2026-10-07 (Michele, the review's D1, D3, D4 as recommended): the road ends where the bank is used (In Moodle, In the
book) or at In your bank; the road flag shows once, not on every question; empty node descriptions get one quiet
summary line per tree, never a warning per node, and never block. Everything else open can wait (§10).

---

## 1. The plan on one page

**What we're building** *(decided)*. An IDEMS web service where maths authors write, check and manage STACK questions,
with as much or as little AI help as they want. Their questions live in a **bank** (a git repository on GitHub, later
also Forgejo). A bank is shared: colleagues see each other's requests and drafts and can pick them up. A bank linked to
a Moodle course through `qbank_gitsync` sends questions to Moodle and brings Moodle's changes back, but that link is
optional: a bank is a bank on its own, and may feed other uses (a PreTeXt textbook, a download for Moodle's import
page). Moodle is one destination, not the foundation. The pipeline and its tools were created by Michele Pancera;
the gitsync bank support in this repo is a colleague's work (PR #2, merged 2026-09-15).

**What this batch builds** *(decided)*: the user interface with all its functions, running on Michele's machine,
designed from the start to become IDEMS's hosted service. It will keep changing: through Michele, colleagues and
Feedback from [an IDEMS colleague]. Hosting, payments and the legal package are planned (Part B) but are not this batch. Pipeline
and agent work only where the interface needs it (for example the agents' "search my files" tool).

**Principles** *(decided unless marked)*:
1. **Agents are optional, everywhere.** An author may never use the agents, use only them, or anything in between.
   Every job (write, edit, check, review, add to the bank, manage requests and drafts, sync) can be done by hand; the
   agents can do the same jobs when asked. No AI key is needed to start.
2. **Looking never acts.** Opening or previewing anything sends, bills and creates nothing; only a button or a
   message does. No request, draft or pull request is created unless the author asks (pressing a button that says so
   counts).
3. **Any bank works; gitsync is optional** *(changed 2026-10-06)*. A bank may serve Moodle, a PreTeXt textbook or
   anything else, so nothing in the core depends on gitsync. Where Moodle is the final use, a gitsync bank is the
   smoothest road, because its authors never import or export by hand.
4. **The banks' structure will change**, so nothing outside one layout module depends on today's folder layouts.
5. **Plain words** on screen; technical names one click away ("Show technical names").
6. **Model- and repo-agnostic** (standing rule): anything that weakens either is flagged before it is done.
7. **Easy for others to change** (recommended): conventional React and FastAPI code, a small design system, one file
   per part of a screen, documented, so colleagues can work on it.

**Decided earlier** (cleanup review D6-D11, 2026-10-01; Moodle sync and layouts 2026-10-03): FastAPI (a Python
web-server library) under React pages written in TypeScript; login with GitHub through a GitHub App, Forgejo kept
possible; authors' own AI keys stored encrypted, never sent back to the browser; uploaded files as searchable context
for the agents; the STACK preview through our server; a Moodle sync in which our server runs gitsync's official
scripts with each author's own Moodle key (stored encrypted), a preview before every sync, deletions as a separate
confirmed step, sync only from the bank's current versions (`main`), gitsync's records ("manifests") committed to the
bank, and download plus Moodle's import page as the fallback. That sync reverses CLAUDE.md's 2026-07-16 "No Moodle
connection" rule for the web app only.

**The roadmap** (one session = one sitting of Michele plus Claude Code; its length is unknown; all sizes are
estimates, re-planned after phase 0 is measured):

| Phase | What you can do at the end | Sessions (estimate) |
|---|---|---|
| **This batch** | | |
| 0. The API (the set of web requests the pages use) | Drive a recorded conversation and a hand edit from a web page on your machine; Streamlit unchanged | 15-30 |
| 1. The web app, local | The mockup approved, then the real screens: writing by hand or with the agents, shared requests and drafts, Materials with search | 35-65 |
| 1b. Moodle sync, local (optional module) | Send to and bring from a test Moodle running on your machine; built only when a Moodle use case needs it | 12-18 |
| **Later** (Part B) | | |
| 2. Hosted for a few invited authors, on IDEMS's servers | 3-5 invited authors log in with GitHub and work on their own banks | 22-38 |
| 2b. Moodle sync, hosted (optional module) | Invited authors sync with a real Moodle, once its admin has issued a key | 5-8 |
| 3. Ready for paying customers | A stranger signs up, writes, syncs, uploads, deletes their data; legal package in place | 25-50 |
| 4. Payments | A start-up fee plus prepaid credit, used per token (direction set by Michele, §10 decision 25) | 5-8 |
| **Total** | | **about 120-215**; this batch about 60-115 |

**These sizes overstate the first working version** (corrected 2026-10-06). Most of what the interface does already
works behind the dev UI (the agents, bank reads and writes, STACK check and preview, hand editing, the PRT form, the
chat), and much of it is already a service (`agents/app_service.py`, `agents/event_stream.py`); the mockup holds the
screens' design. The table also counts what doesn't exist yet: Materials, shared requests and drafts, the quick
change, the bank check, Moodle sync, six languages, matching every dev-UI feature. With a multi-agent build
(ultracode), estimates, not measured: **today's features working in the new interface on Michele's machine, about
1-2 weeks**; a PreTeXt screen, several days more; each new feature days to a week, added when wanted; safe to host
for invited authors, a separate few weeks with IDEMS. The real pace is set by Michele's review rounds, the steps that
must run in order (the API before the pages), and the prompt lines written together.

**Next** (2026-10-06): (1) the mockup first: brought in line with this plan (one view, node descriptions, My
conversations, a draft PreTeXt screen), then its multi-agent review, then fixed and republished (`TODO.md`); phase 0
(§0) may run alongside, since it doesn't depend on the screens (Michele's call at the start); phase 1's screens
only after Michele has seen the reviewed mockup;
(2) Michele talks to IDEMS on 2026-10-07 (§8.1, with the questions added that day); (3) the Sonnet 5 price fix and
the Grok check (decisions 5 and 6, both approved, not done). The clickable mockup is done (2026-10-04/05, §3.7).

---

## 2. How the design was chosen

Three UI concepts were each designed from one point of view and pushed to an extreme, then scored by three judges.
The names say the point of view, not who may use the result: [teacher_first](webapp/concept_teacher_first.md)
(designed from a newcomer's seat: as simple and guided as possible), [expert_workspace](webapp/concept_expert_workspace.md)
(from a daily STACK author's seat: dense and fast) and [conversation_centre](webapp/concept_conversation_centre.md)
(the chat with the agents as the page). Below, the winner is called **the guided design**: one design for everyone,
simple at first contact, with the expert tools one click away. teacher_first won on total (105, 103 and 93 of 150) and on
a newcomer's first question (26 of 30, against 22 and 11). Its layout: the question is the centre of the page, a row
of steps runs across the top (Plan, Build, Review, In your bank, In Moodle), there is one main button for the next
step, and the assistant sits in a panel beside it. conversation_centre made the chat the page, with the question in a
side panel; it was close and showed progress and Stop best, so those parts were taken.
- **Taken from conversation_centre:** a build card that fills in step by step; Stop in three places that act as one
  (the top-bar pill, the build card, and Send, which turns into Stop); "Build 2" (a new try after your feedback)
  named apart from "attempt 2 of 3" (an automatic retry); "Added to your bank" only after it really happened; a
  safety card before an agent changes the bank.
- **Taken from expert_workspace:** *What changed* and *Question tests* in the review; an Activity log; a model menu;
  "Show technical names"; versions and compare.
- **Rejected:** an editable XML view (Michele, 2026-09-30); "pause after every round" (Michele, 2026-07-19); the
  many-pane editor shell; bulk edits; ticks on the Planner's own claims; duration promises.
- **Added after Michele's review (2026-10-04):** writing by hand as a first-class road (principle 1), and the shared
  requests and drafts (§3.3). The guided design was built around one question at a time, so both are new.

**Decision 1** *(decided, 2026-10-04)*: the guided design is the base, for two kinds of user: newcomers to STACK first,
and STACK experts, for whom switching to the expert tools must feel natural (§3.1). The conversation-centred layout
is still to be seen in the mockup: Michele may turn the question page into an editor that can also work purely
through the AI (§3.6). *Revised 2026-10-05:* the expert view became a simple view and a full view (§3.1, §10.2b),
and the conversation-first arrangement is built in the mockup as a switch on the question page, still to be judged.

---

## 3. The design

Every screen, state and word of the original design: [ui_synthesis.md](webapp/ui_synthesis.md); the Moodle screens:
[ui_sync_addendum.md](webapp/ui_sync_addendum.md). This section says what changes and what matters most.

### 3.1 Navigation

- **Top bar:** bank switcher · *Questions* · *Materials* · **+ New question** · a status pill (while something runs
  or waits for you, with elapsed time and Stop) · Help · your menu. Every view has its own address.
- **Questions has three tabs** (recommended): *In the bank*, *Drafts* (unfinished work, by anyone), *Requests* (open
  requests for questions, i.e. the repo's issues). Each draft and request shows who is working on it and since when.
- **Assistants, when you want them:** the Concierge for the bank, the Planner for a question, beside it. The AI author
  writes and the reference picker chooses STACK reference sheets, inside a build.
- **Simple view and full view** *(replaced expert view after Michele tried the mockup, 2026-10-05: "too much text
  and too many things going on", "I'm not liking expert mode")*: one switch in your menu, remembered, reversible. The
  simple view, the default, shows the bank switcher, the bank's questions and a blank chat (no greeting, no starters,
  no captions); no Materials, no Drafts/Requests tabs, no technical names. The full view adds those, the Moodle
  details, the model menu and Activity log, and Ctrl+K. Expert view's denser layout and side-by-side panes are gone.
  Later the same day Michele was no longer sure two views are needed (decision 45), then: keep both for now, and
  look at it again in the next multi-agent review of the mockup.
  **Superseded 2026-10-06: one view** (Michele: "we are going to have one view, at least for the moment"; decision
  45). It starts from the simple view, and what the full view added appears only where it has something to show
  (decision 45's shape, below). No view switch. The mockup has one view since 2026-10-07.
- **A question's row shows its idnumber and its tags**, and search matches title, idnumber and tags
  (Michele, 2026-10-05). The question's page shows them under its title.
- **The Concierge advises on tidying a bank** (Michele, 2026-10-05; decision 44): same titles, a shared idnumber
  (Moodle's import keeps only one), missing idnumbers, idnumbers in two patterns, titles that are only a code,
  categories named after a state ("not yet in Moodle") or one subject in two categories, untagged questions. Code
  finds these facts, a "bank check" the Concierge reads (a rule the code can check goes in the code); the Concierge
  adds the judgement and the words. Advice only: doing it to many questions at once waits on decision 42. On a bank
  linked to Moodle, moving a question to another category makes a new Moodle question and leaves the old one, so
  each move is agreed first.

### 3.2 Two key screens (example values)

```
| Plan ── ◉ Build ── Review ── In your bank ── In Moodle   (● Testing with STACK · 1:44 [■ Stop]) |
| THE DRAFT                                 | ASSISTANT · Planner ▾        Conversation  Activity |
| Appears as soon as it passes STACK.       | ┌ BUILD 1 ─────────────────── 1:44 [■ Stop] ┐     |
|                                           | │ ✓ Chose 3 reference sheets                │     |
|                                           | │ ✗ STACK found a problem: "Error(s)…"      │     |
|                                           | │ ✓ Attempt 2 of 3 · fixed it ▸ 31 s        │     |
|                                           | │ ● Testing the draft with STACK…           │     |
```

```
| Plan ── Build ── ◉ Review ── In your bank ── In Moodle              (● Waiting for you [■ End]) |
| [Try it]  What changed  Question tests (4) | FROM STACK  ✓ Builds  ✓ 3 of 4 tests as planned    |
| Factorise:  x² − x − 6                     | MARKS TO CONFIRM (1 left)                           |
| [                    ]  [ Check ]          |  A student types the expanded  x² − x − 6           |
|                                            |  You planned: no marks · STACK gave: full marks     |
|                                            |  [ Yes, keep full marks ]  [ No, fix it ]           |
|                                            | [ Add to bank ]  Confirm 1 mark first               |
```

### 3.3 The flows

**First visit.** Sign in with GitHub → pick a bank ("Use a bank I already have" pre-selected; "Start a new bank" also
offered: until we have checked that our GitHub App may create a repo in a personal account, it opens GitHub's own
new-repository page and brings you back) → *optional:* add an AI key, with a "what's a key?" explainer ("You can write
questions by hand without one") → your bank's Questions page.

**Preview.** Any question renders through our server *(decided)*: try it as a student, change the variant (the random
version), switch language; a red warning shows when your own correct answer gets less than full marks.

**A new question, two roads** (+ New question):
- *Write it myself:* a blank Moodle-like form, or a copy of an existing question. Live preview and STACK checks as
  you go (they need no AI key and cost nothing).
- *Write it with the AI author:* goes straight to the Planner (no billed Concierge turn) → a plan card → *Build it* →
  the build card (thinking folds to "▸ Thought for 52 s", opens with one click, stays in the transcript; elapsed time
  only, never a duration or a running cost).

**Mixing, both ways.** From the editor, *Ask the AI author…* about the whole question or one section opens the Planner
on your current version. After a build, you edit by hand while the Planner waits, and it picks your edit up with your
next message (as the dev UI's "Save & tell Planner" does today).

**Quick change** *(decided by Michele, 2026-10-05)*. A small, contained request from a question's chat ("say *Find*
instead of *Determine*") skips the plan and the build loop: the AI author returns targeted edits (the exact-substring
edits of `agents/edit_apply.py`), STACK checks them, and the changed version shows in the preview with *Keep it*
(Add to bank or Save draft, as for a hand edit) or *Undo*. No request, and no draft until you keep it. Requests and
plans stay for new questions and real redesigns. Needs a Planner route and a prompt line, written with Michele.

**Files and screenshots in the chat** *(asked by Michele, 2026-10-05)*: a paperclip on every chat box and on New
question, plus paste (Ctrl+V) and drop, so a screenshot or a file can be what a question is made from. How an image
reaches a model that can't read images is open (decision 41).

**Review and Add to bank.** Two cases:
- *After a build:* STACK's facts, the Planner's words (attributed), and **marks to confirm**. Clear-cut decisions are
  buttons our server checks (*Add to bank*, *Keep as draft*, *Discard*): *Add to bank* stays off until every mark is
  confirmed. *Ask for changes* opens the chat for free text, read by the Planner as today *(decided, decision 4)*.
- *A question written or edited by hand:* *Check with STACK* (the question builds, its question tests run), then
  *Add to bank* with one confirm. No Planner review needed.

**Edit by hand.** A form with Moodle's own sections and labels: the response tree (PRT) as a node table plus a
drawing, question tests folded, penalty 0 on every new question (house rule, already in code), a live preview.
**Every PRT node says what it checks** (Michele, 2026-10-06): the drawing shows each node's description beside it,
or its test when it has none (`tree_dot()` in `ui/prt_editor.py`, moved to `agents/` with the rest of the PRT form);
the AI author must write one for every node (`find_undescribed_nodes()` in `agents/author_scope_check.py`). Open:
whether the hand editor warns on an empty description (rec: a warning, not a block, since agents are optional
and older questions have none).

**Save.** *Save draft* (a version that doesn't change the bank yet) and *Add to bank* (it becomes current).

**Shared work** *(direction decided by Michele; details recommended)*:
- *Start working on this* on a request: assigns you to it on GitHub (the issue's **assignee**, GitHub's own "who is on
  this" field), creates the draft (a branch with a draft pull request linked to the request), and asks how you want to
  write it (by hand or with the AI author).
- The same button on a question in the bank creates a draft and marks you on it. No request is created unless you ask.
- Opening a draft someone else is on: "Anna has been working on this since Tuesday." *[Ask Anna]* (opens the GitHub
  conversation) · *[Continue anyway]* (adds you too). A soft flag, never a lock.
- *New request* writes an issue ("We need 5 questions on eigenvalues"), by hand or through the Concierge.
- Who may see and change a bank is GitHub's business (the repo's collaborators or an organisation's teams), so we
  build no "teams" feature of our own in this batch (§10 decision 39). Teamwork with roles is wanted later (2026-10-06),
  so the data and the permission check are built to take it (§5.1).
- Forgejo has issue and pull-request assignees too: believed, UNVERIFIED, checked before Forgejo work starts.

**Download for Moodle** checks the file and downloads the full import-safe form.

**Materials** *(in this batch, decided 2026-10-04; where they live, Michele 2026-10-05)*: upload notes, exercise sheets,
exams (PDF, text, LaTeX). Use them yourself (open one beside the editor) or let the agents search them ("make a
question from exercise 3"). A file's text is content, never instructions. **Each file is yours, and you choose,
bank by bank, whether it is in that bank and who sees it there**: everyone working on the bank, or only you (one file
can be private in every bank, in two banks, or in none yet; Michele, revised 2026-10-05). The agents read a file only
in a bank it is in. Adding a file asks who sees it in the bank you're in, private by default, and says when the bank
is public; its menu changes its banks later. Simple text extraction and keyword search; meaning-based
search waits for decision 30. Reached from your menu and beside the paperclip (one view, decision 45).

**Settings:** AI keys (optional; never shown again once saved) *(decided)*, models per agent, banks, Moodle sites.
**Usage:** what the agents used, shown outside conversations only.

**Every screen** is drawn empty, working, in error and done; every error says what happened, whether anything was
lost, and one way out.

### 3.4 Words on screen

| Behind the scenes | On screen |
|---|---|
| the people using it | **authors** (on screen mostly "you") |
| Author agent | **AI author** (in code it stays `author`) |
| git repository | **bank** ("Not Moodle's question bank: you move questions there by sending or downloading") |
| issue | **request** |
| branch + pull request / merge | **draft** / **Add to bank**; a commit on the bank's main copy is a **version** |
| issue / PR assignee | "working on it" |
| Planner's approve / reject / pause / abandon | Add to bank / Ask for changes / Keep as draft / Discard |
| qtest verdict; qtest; PRT | **mark to confirm**; **question test**; **potential response tree** ("how it's marked" outside the editor) |
| random seed; one run of the agents | **variant**; **conversation** |
| Retriever; API key; Moodle web-service token | **reference picker**; **AI key**; **Moodle key** |
| gitsync manifest; import / export | **link**; **Send to Moodle** / **Bring from Moodle** |
| import-safe / compact XML | **the full form** / **a short form** |

"Request" for an issue and "AI author" for the agent are decided (decision 40).

### 3.5 What a question saves in the bank

The question's XML (always the full, import-safe form) and its description (what the question is meant to test,
which a colleague picking it up needs). **No log file** in banks the web app writes *(decided 2026-10-04: "yes unless
there is a clear reason")*. None was found: the only reader today is one Concierge tool, `read_question_metadata`
(`agents/concierge.py:341, 819`); the web app answers "what happened to this question" from the bank's version
history and the stored conversations. Removing that tool from the Concierge is a prompt change, worded with Michele
(decision 8). The dev tool keeps its log until we change the pipeline. File names and places may change (principle 4).

### 3.6 The mockup comes first

Phase 1 starts with a clickable mockup (Michele's rule: mockup first, every state designed): no backend, fake data,
real questions from `reference/examples/`, never invented maths; a small design system first; plain words;
WCAG 2.1 AA; desktop first, not broken on a tablet; phones are not a goal (Michele, 2026-10-05). It covers every flow in §3.3, both roads (by hand and with
agents) and the mixed one, shared work, Materials and Moodle sync, with every state, in the simple and the full
view (expert view until 2026-10-05). Before Michele sees it, it is walked through as a newcomer and as an expert.

The question page is also shown in a **conversation-first arrangement** (the chat wide, the question beside it as
cards), switchable in the mockup, so Michele can compare the two. Possible direction (Michele): one editor page that
also works purely through the AI, i.e. everything the form does can be asked for in the chat, and the form follows.

### 3.7 The mockup, as built: the reference for every screen *(added 2026-10-06)*

Built 2026-10-04, revised through Michele's notes rounds 1-4 on 2026-10-05 (log of those days; commits `c6b2145` to
`e0d396a`). Published at https://claude.ai/artifact/WH1Au2LexmitFz57g9um3z (private to Michele).

**Which wins.** For what a screen shows and says, the mockup wins over `ui_synthesis.md` and the older detail files
(they still have expert view). For behaviour, data and rules, this plan wins over the mockup; where the two differ
and this section doesn't settle it, ask Michele.

**Where things are** (`docs/webapp/mockup/`, its README lists every file):
- `src/` is the source: `styles.css` (the design system's tokens and every component), `components.js` (the
  components), `screens/*.js` (one file per area: shell, setup, questions, question, editor, ai, shared, materials,
  moodle, settings, design), `core.js`, `app.js`. `build.py` makes `mockup.html`; `dist/` is not in git.
- The design system has its own page in the mockup (`screens/design.js`): tokens and every component state.
- Acceptance tools to reuse on the real pages: `tools/smoke_test.py` (every screen, every state, at 1440, 1024 and
  390 px), `keyboard_test.py`, `walkthrough.py`, `contrast_check.py` (WCAG pairs in both themes); Playwright with
  Chrome.

**Visual decisions** (log 2026-10-04, part 2): IBM Plex Sans and Plex Mono (plain zero, l/1/I distinct); the deep-teal
accent on a cool, teal-tinted neutral; every text and edge colour pair AA in both themes; the student preview stays
light in the dark theme, as Moodle shows it; the bridge mark (`tools/brand_mark.py`).

**Settled in the notes rounds and shown in the mockup**, not described elsewhere in this plan: a Category dropdown and
foldable categories in the list; the editor's "How it's marked" column removed; the preview can be hidden; a close ×
on the Concierge panel; no "Jump to" menu; a question's chat lists the open requests about it, as ticks.

**Shown in the mockup, to build too:** the Help drawer; Ctrl+. stops a build; the Versions and compare
page; the edit-conflict dialogs ("Anna added version 6… your draft is based on version
5", save into a new draft of your own); Moodle's "changes on both sides" screen with *combine*; question-page states
such as "STACK down" and "Older version"; a read-only "Show the XML difference"; Settings with Assistants, Question
defaults, Display (renamed from Workspace, a word kept for §5.1's workspaces) and Account (including deleting the account); Usage by day, question and assistant.

**Aligned with this plan and reviewed, 2026-10-07** (log of that day): one view (decision 45); node descriptions in
the PRT tree, with a warning (not a block) on an empty one; My conversations (decision 9); first PreTeXt screens
(§6.1), from SRM-Textbook's real data and marked as a draft for Michele to shape; Moodle optional (§4): its states
and buttons show only on a bank linked to Moodle. Shown as a flagged best guess, not decided: the road bar for a
question made by hand or by a quick change. Decided 2026-10-07 (D1): the road's end on a bank with no Moodle link
names what uses the bank, Moodle or a book, or ends at In your bank. The review's open decisions are in `TODO.md`.

**In this plan, not yet in the mockup:** the quick change inside the editor; preview and chat in their own windows
(only simulated). People, dates, requests, Moodle states, materials and usage are illustrative; the questions, marks,
STACK messages and the book's exercises are real (its README).

---

## 4. Moodle sync (optional), and banks independent of layout

**Not a requirement** *(Michele, 2026-10-06)*. The question banks will also be used outside Moodle, for example by
PreTeXt textbooks, so gitsync is no longer something the web app needs. It matters only where Moodle is the final
use of a bank. Consequences: sync is a module a bank opts into (phases 1b and 2b can wait or be dropped without
touching the rest); no screen, setup step or test outside this section may assume a Moodle link; and the layout
rule in 4.3 binds only banks that choose to sync. Everything below describes that optional module.

Detail: [ui_sync_addendum.md](webapp/ui_sync_addendum.md), [tech_sync_addendum.md](webapp/tech_sync_addendum.md),
[research_gitsync.md](webapp/research_gitsync.md), corrected by [review_resolution.md](webapp/review_resolution.md).

### 4.1 What the author sees

- **Three new things:** a **Moodle site** connected with your own Moodle key *(decided)*; a **link** from a bank to
  one Moodle question bank (colleagues see it; each syncs with their own key); **Send**, **Bring**, **Remove**.
- **The administrator message.** Only a Moodle admin can make the key, so a ready message asks them to install
  gitsync (and the `qbank_importasversion` plugin it needs), enable it for *your* account, restrict the key to our
  server's address with an end date, and add no other functions.
- **Choosing the Moodle place means pasting its address** in v1 (recommended): no gitsync function lists courses or
  question banks, and asking the admin for more functions widens the key.
- **Status, once linked:** a Moodle column ("Changed in Moodle" and so on) with "Checked 4 min ago". Opening the
  Questions page reads Moodle's state (no change on either side), with your own key, at most once a minute per link
  *(decided, decision 36 b)*; ↻ checks again. A page never uses a colleague's key.
- **Send** previews exactly what changes *(decided)* and is never charged. If a question was changed in Moodle and
  not yet brought in, gitsync refuses the whole send (`classes/import_repo.php:1169-1185`), so the preview offers
  *Bring from Moodle first*.
- **Bring** arrives as a draft you review *(decided, decision 14)*, except the first import into an empty bank.
- **Remove** is its own screen *(decided)*: nothing ticked, a dialog saying what Moodle does (deletes every version,
  or hides a question a quiz uses).
- **Stop** a sync = stop after the current question; a re-run makes no duplicates. Non-STACK questions are view-only;
  v1 talks only to https Moodles (both recommended).
- **Only a person starts a sync**, by pressing a button; agents get no sync tools in v1 *(decided, decision 19)*.
- **A public bank** needs an explicit "I understand anyone can read these questions" before linking or bringing
  questions in *(decided: warn, don't refuse, decision 20 b)*.

### 4.2 How it works

- **A sync program** in its own sealed package (PHP, gitsync's language, plus one gitsync copy per supported version)
  runs one sync at a time on a fresh copy of the bank's `main` *(decided)*. It never holds GitHub access.
- **Our gitsync copy must be exactly the version installed on the author's Moodle**
  (`classes/external/get_question_list.php:145-153`); a site that upgrades first sees "sync unavailable" until we add
  it.
- **The critical fix (planned, not built):** the first design wrote the author's key into gitsync's PHP settings file,
  so a crafted key could run code on our server. Instead a fixed `config.php` only reads a data file written for that
  run, the PHP part runs under its own operating-system account that can't read the rest of the server, and a test
  feeds it hostile keys.
- **gitsync can't preview, asks yes/no questions on the keyboard and reports success even when it gave up**
  (`classes/cli_helper.php:825-827, 954-964`). Our program answers only with what you approved, stops at anything
  unexpected, and checks the result in the bank.
- **After each send**, a small record commit (the manifest only, checked in code) goes straight into the main copy
  *(decided, decision 15)*; a send can't start while the last record awaits approval *(decided, decision 17)*.
- **Add to bank and a sync never overlap**; an open draft doesn't block a sync *(decided, decision 18)*.
- **One checked exit for Moodle traffic**: https only, internal addresses refused, one fixed internet (IP) address
  all our Moodle traffic comes from, so admins can allow only that address.
- **Content from Moodle is untrusted:** it reaches agents as content, never instructions.

### 4.3 gitsync dictates the shape of linked banks

gitsync insists on its own shape: questions under `top/`, one folder per Moodle category, and a manifest saying which
file is which Moodle question; renaming or moving a file makes a new Moodle question. Decision 12, decided (a):
- **(a)** Banks that sync keep gitsync's shape, whatever else changes; banks that don't sync can have any shape. One
  layout module (the "driver") is the only code that knows folder names and the only writer of manifests, so changing
  a shape means changing that module only. This matches principle 3.
- **(b)** Any bank can sync; at sync time we build a temporary gitsync-shaped copy. Freer, but every sync goes
  through a translation, and whether gitsync accepts such a copy is UNVERIFIED.

The driver grows out of today's `BankLayout` (hard-coded at `agents/question_bank.py:282-290` and
`bank_tools/check_import_safe.py:71-72`). Questions get a server id that never changes. **The agents still think in
paths** (`agents/planned_authoring.py:151, 326-330`; `agents/navigation_request.py:87-88`;
`agents/concierge.py:321, 447, 490`); they will name questions by id and category, with wording co-written with
Michele (decision 8). Existing banks move later; for now only the small move that links a native bank to an empty
Moodle bank *(decided, decision 13)*.

### 4.4 Other things to get right

- **STACK versions differ:** a question may fail on a school's older STACK; whether a site's version can be read is
  UNVERIFIED.
- **Admins may say no:** a site's IT may decline gitsync. Setup never requires
  Moodle, and download stays a full road.
- **gitsync is beta:** v1.2.1-beta of 2026-09-02 (https://github.com/maths/moodle-qbank_gitsync); no moodle.org
  listing found (UNVERIFIED); four tagged releases between 2025-05-23 and 2026-09-02 (measured). Nobody is known to
  run its scripts on a server (UNVERIFIED), so **spike S1** (a short test on throwaway local Moodles 4.5 and 5.x)
  opens phase 1b.
- **Re-send noise:** after a Bring, the next Send re-sends each brought question once as a new version.
- **Safeguards for the Moodle key** (gitsync's docs: "like a manager password"): your own account, our address only,
  an end date with a reminder, deletion only on the Remove screen; a manifest changed outside our record commit
  blocks sync; the same key pasted by a second account is refused.

### 4.5 What it reverses, and what is owed

`CLAUDE.md:83` says "This codebase makes no network call to Moodle and holds no Moodle credentials." The sync reverses
that for the web app only; the terminal and Streamlit keep the download route. Done: the log entry and a note under
CLAUDE.md's rule. Owed when the sync is built: rewrite that CLAUDE.md section for what is built (Michele: yes);
reword the Concierge's Moodle lines together (`agents/concierge.py:171-174, 282-284, 348-349, 685`; Michele: "do this
together"); rewrite the checklist's "no network call to Moodle" items (Michele: ok).

**Still no student data.** gitsync's six web-service functions touch only question-bank and quiz-layout tables, never
attempts, users or grades (checked in the plugin's code, [tech_sync_addendum.md](webapp/tech_sync_addendum.md)
§12.1). Our system never deals with students; Moodle does.

---

## 5. Architecture for this batch

Detail: [tech_plan.md](webapp/tech_plan.md), amended by [review_resolution.md](webapp/review_resolution.md).

```
 Browser: React pages + preview box (separate address, no app cookies)
    ▼  web requests + a live event feed
 FastAPI (on agents/app_service.py) ──▶ STACK-API (local Docker now; IDEMS's server later)
    │ conversations as threads         ──▶ GitHub (your access)
    │ sync jobs (1b)                   ──▶ AI providers (your key, only when you use the agents)
    ▼
 Postgres (in Docker, from phase 1) · bank copies on disk · uploaded files on disk
```

- **The API (phase 0)** wraps today's service, `agents/app_service.py`, and the event stream,
  `agents/event_stream.py`. The pure logic the Streamlit pages hold today (the editor's store, the PRT form, preview
  preparation, the run status in plain words) moves from `ui/` into `agents/`, with Streamlit importing it from there,
  so both front ends share one copy.
- **Live updates:** every event is numbered; a reconnect asks for "everything after N", so a refresh loses nothing
  and a conversation reattaches (decision 9: one conversation per tab, listed under "My conversations").
- **A conversation's life:** created (nothing billed) → working ⇄ waiting for you → finished, stopped or crashed;
  Stop works in every live state. Each click carries a unique number, so a double click counts once; a reply with no
  open question is refused (today it is queued blind, `agents/app_service.py:266-278`).
- **Hand work needs no agent run:** editing, checking with STACK, saving, Add to bank, requests and drafts are plain
  API calls. Today a hand edit can only be saved before any agent runs or while the pipeline waits
  (`agents/app_service.py:536-562`); that rule stays for a question a conversation is working on.
- **Browsing as fast as the mockup** (Michele asked, 2026-10-05). The mockup is fast because every list and preview
  is built into the page. The real app gets close by reading from the server's own copy of each bank (§7.2).
  Measured on Michele's machine: listing a bank ~25 ms, reading all 37 questions of one ~100 ms, a question's history
  ~35 ms; one round trip to GitHub 1.6-2.4 s. So GitHub is asked when a bank is opened and in the background (the
  "2 min ago" refresh), never on a click; the browser keeps the list it has; a STACK preview (0.07-0.37 s on the
  local server; 5.8 s from IDEMS's when it wakes up) shows a placeholder, is cached, and can start on hover. Still
  slow: a bank's first open on the server (a clone of 2.4-8.7 MB), saving (a push to GitHub), Moodle sync, and the
  agents (next point).
- **How long the agents take** (Michele: "We cannot have a service that takes 13 minutes", 2026-10-05; measured from
  the PR #103 live test's own logs and re-checked by a second reader). The 13 min (778.8 s) was the whole sitting: a
  new question from scratch, from the first Concierge message to the merge. About 2.6 min of it was Claude Code
  playing the user. The service's ~10.4 min were spread over ten separate waits: ~9.3 min of AI-model calls (the
  Planner 4.9, mostly its reasoning while writing the plan, 97 s, and reviewing the draft, 76 s), up to ~1 min of
  git/GitHub and other local work, and ~3 s of STACK checks. ~4 min of it (38%) was recovering from mistakes: the
  first build failed all three rounds on format errors (from clauses that morning's prompt cut had dropped, since
  restored), the second needed three rounds, and the Planner said "merging" without pressing its button. Without
  those, ~6.4 min of machine time, the longest single wait ~2.8 min (the build and the first review). Two runs is a
  small sample. The levers, in the order of our priorities (no bugs, quality, then speed): fewer failed rounds
  (code that catches or accepts known format mistakes, a pre-check for known Maxima mistakes, the review decision
  as a button); fix rounds as targeted edits instead of full rewrites (usually ~5 s against 25-40 s); git and GitHub
  off the waiting path (push in the background; an estimated 30-50 s); no reference picker on a format-only retry;
  the quick change for small edits (an estimated 25-60 s); and showing the stage and round while it works. Not
  without a measured comparison: lowering the Planner's effort or changing its model, since its slow calls are its
  judgement. Checking every round on several variants costs ~1 s each, so it is a quality lever at almost no time.
- **A long wait always says what is happening** (Michele, 2026-10-05). Anything over about a second shows that it is
  working; anything that can take several seconds says what it is doing and roughly how long, in plain words, and
  offers Stop where stopping is safe. Never a frozen screen. In the mockup: a bank's first open ("Copying ‹bank› from
  GitHub. The first time only"), STACK waking up ("about 6 seconds; the next ones are quick"), Add to bank
  ("Adding…, saving it to your bank on GitHub: a few seconds"), Moodle sync, and the agents (the stage, the round,
  the live thinking, Stop).
- **Shared work:** requests and assignees go through the repo-host interface (GitHub now, Forgejo later), never the
  `gh` command-line tool; today's 18 `gh` call sites in `agents/question_bank.py` (measured) move behind it.
- **Materials:** files on disk now (a storage bucket when hosted), text extracted once, keyword search, an agent tool
  "search my files" with page citations and caps on how much it reads per call.
- **The STACK preview** goes through our server *(decided)*; teacher HTML runs in a box on a separate address. A checker
  over every HTML field flags scripts, frames and outside addresses as "to confirm" before Add to bank, Send and
  Download, because a question we write ends up in front of students through Moodle.
- **IDEMS's STACK server** (https://stackapi-1-43834256136.europe-west1.run.app, on Google Cloud Run in Belgium):
  probed 2026-10-04 with one sample question. Render answered in 5.8 s (probably waking up: such servers sleep when
  idle), test in 0.4 s; validate, grade and download exist; browsers may call it. It does not return the question
  note our local server returns, so it may run another STACK version (UNVERIFIED). The server's STACK address is one
  setting (`STACK_API_URL`); we switch once IDEMS confirms the version and that it can take our test traffic.
- **Usage table:** one row per AI request (who, agent, model, tokens, cost from a dated price table), built now
  because metering and the usage page both need it.
- **Two existing races**, found by reading and not reproduced (`agents/question_bank.py:1006-1009, 1036` reuse one
  worktree; `:1338-1385` can sweep away a just-created one), are fixed in phase 0 with tests.
- **What keeps working:** Streamlit (no phase is done until it has been clicked through), the terminal pipeline, the
  live-test skill, `bank_tools`, and the `QUESTION_BANK_ROOT` fallback `tests/conftest.py` relies on. Tests:
  `python tools/affected_tests.py --run` on every change; on the TypeScript side the list of server requests is kept
  in a file the pages are checked against, so a server change that breaks a page fails a test.

### 5.1 Four foundations, laid in the first build *(decided by Michele, 2026-10-06)*

Batches of questions, quizzes, teamwork with roles and institutions as customers are all wanted later (meeting with
two IDEMS colleagues, 2026-10-06, log of that day). Batches and quizzes are mostly additions. Teams and institutions are
not: permissions and ownership touch every saved row and every request, so retrofitting them means revisiting all of
it. These four cost days now and save weeks later. They build no teams feature (decision 39 stands for this batch);
they keep the door open.
1. **Everything belongs to a workspace**, never directly to a user: banks, links to Moodle, Materials, conversations,
   usage rows, settings. A workspace is an institution, a team, or one person; at first every author gets a
   workspace of one, created at sign-up, and the screens never mention it. Teams, roles and per-institution billing
   then plug in without moving data. This settles the "billing per workspace" default (§10.5) as *the unit
   exists*; how a workspace pays still waits on decision 25.
2. **One permission check every action goes through**, on the server: "may this person do this to this thing?".
   At first it knows one rule (members of the workspace may do everything); later it learns roles (author, reviewer,
   editor, admin) in that one place. No request handler decides access on its own; a test fails any route that skips
   the check (the same test as §7.1 point 6).
3. **Agent runs are background jobs**, not tied to a browser tab or to one question: a job has an id, a workspace, a
   state, and its event stream (§5, "Live updates"). A tab attaches to a job and can detach; closing it doesn't stop
   the job. A batch later is "start many jobs plus one review screen"; moving jobs to separate workers (decision 26)
   changes where they run, not what they are. This fits decision 9 ("one conversation per tab, listed under My
   conversations"): a tab shows one conversation at a time, the conversation is a job on the server, and My
   conversations lists the jobs a tab can reattach to.
4. **Login that can take more than GitHub.** A person's account is ours, with GitHub as one *linked identity*;
   access to repos is a separate *connection*. GitHub stays the only way in at launch (decision 21), but an
   institution's own login (Microsoft, Google, SAML) or e-mail becomes an addition, not a rewrite.

**On Michele's machine (phases 0-1)** there is no login screen: one built-in local account in one workspace, made at
first start, with the local `gh` login and `.env` as its connections. But the code already passes the account and
workspace through every request and asks the permission check, so hosting swaps in real sign-in without touching
handlers. Phase 0 keeps these records in code or a file; the database arrives in phase 1 (local Postgres in Docker,
§5; the open "local Postgres from phase 1" in §10.4, rec yes). The tables are designed with the workspace column from
the first migration.

### 5.2 The objective behind everything: the app editable like the repo *(stated by Michele and an IDEMS colleague, 2026-10-22)*

A standing objective, not a step of this batch (issue #27; log 2026-10-22, "Everything in the app editable"). As much
of the app and the repository as possible is visible in the interface and editable, almost as if one were working with
the repository itself, and pieces can be added and removed. Our defaults stay (STACK authoring with our pipeline and
code); users then decide. The pipeline is the first and main case: agents added, removed, edited and rewired (Planner to
a Reviewer, a loop here or there), and the deterministic code between them changeable too.

What every design in this plan is judged against from now on:
- **A feature is a piece**: a file or folder in the repo with a type, an editor in the interface (plain text as the
  fallback) and a default. The repo's structure is the app's structure (the onion's rule, issue #13, made general).
- **Edits are layers over the default**: the main repo, then the bank's copy (through a PR), then the person's own
  copy; changing it for everyone is an issue or PR to the main repo.
- **Pipeline code is blocks with a contract**, wired by a definition file the code reads, not by Python control flow.
- **Content and wiring are editable everywhere; a person's own code runs only on their machine, in a sandbox, or
  after review and CI through a PR**, never unchecked on IDEMS's servers (§7, §8).
- **Our pipeline is the default instance, shown as such**: what a person's version changes, and any check it removes,
  is visible; "back to default" everywhere.

Open: whether the hosted app lets a person rewrite the interface itself (Michele and an IDEMS colleague; the biggest cost driver); how
a person's copy follows updates to the default; a colleague's similar work to look at first.

---

## 6. This batch, step by step

| Phase | Done when | Checked by | Gate |
|---|---|---|---|
| 0 | The API drives a recorded conversation (events, thinking, reply, Stop, reconnect) and a hand edit (check, save, download) end to end, proved by API tests (no throwaway page, 2026-10-07); no database code under `agents/`; the new prompt lines co-written | API tests, full suite, a Streamlit click-through; one billed run only with Michele's go | Re-plan from measured sessions |
| 1 | Mockup approved; every Streamlit capability matched or dropped with Michele's yes; both roads and mixing work; requests and drafts with "working on it"; Materials with keyword search; screen text in one file per language | Browser tests on recorded runs; one billed live test with Michele's go | Do Michele and 2-3 authors want to use it? |
| 1b | On a test Moodle on Michele's machine: both directions match their previews; Stop leaves no duplicates; Remove deletes exactly what was ticked | Spike S1 first; slow tests | S1 passed |

Phase 0 runs in two parts (2026-10-07): **part 1** moves run status, the editor store and the preview helpers to
`agents/` and fixes the queued-reply and save-path bugs; **part 2** is FastAPI with the four foundations (minimal,
§0) and its API tests. Both done 2026-10-07 (log of that day).

Inside phase 1, in order: the mockup (done, 2026-10-04/05) → the design system → **the first slice** (its first React
screen is phase 0's end-to-end proof): browse and
preview → edit by hand, check, save, Add to bank → the agents (plan, build, review) → mixing → **PreTeXt textbooks**
(a mockup screen first, §6.1) → requests and drafts → Materials → settings and usage. The first slice is what the
case study shows working (2026-10-06). Each step ends with the dev UI still working.

### 6.1 PreTeXt textbooks in the interface *(wanted, high priority, 2026-10-06; not designed)*

Today a Claude Code procedure does this (`.claude/commands/stackify-textbook.md`, scripts in `textbook-stack/`),
proven on SRM-Textbook (11 questions embedded and live: 10 quick reviews and one in Chapter 2's text, PRs #30–#40) and on the Ghana book. It
deliberately skips the pipeline's agents. To design, mockup screen first, with Michele:
- **Link a book** (its repo) to a bank; the book's own repo stays the home of the embedded questions (`<stack>`
  elements under `assets/stack`, built by the PreTeXt CLI).
- **List its exercises**, each with what's worth turning into STACK (the procedure's inventory and evaluation, steps
  2-3) and which already have a question.
- **Build one** through the normal roads (by hand, or the Planner and AI author), with the exercise's text and
  solution passed along with the request (not through Materials, which is not in this build).
- **Embed it**: edit the chapter's `.ptx`, preview the built page, and open a PR on the book's repo, only when the
  author asks (plan principle 2; ask before every write on a colleague's repo).
- A chapter is a natural batch (decision 42). Known pitfalls are in memory and the procedure: the book's own
  numbering vs the conversion's, lxml 6.1.3 breaking the PreTeXt CLI, PRT feedback dropped without
  `<specificfeedback>`.

---

# Part B: later

## 7. Keeping users apart, and what we store

### 7.1 Keeping users apart, in plain words

One server, many authors at once; the danger is one person seeing or changing another's things by a bug. Today's code
was written for one user, so in places it quietly falls back to Michele's keys and banks when it doesn't know whose
they are (`agents/session.py:184-203`). The fixes:
1. Each user's copy of each bank lives in its own folder.
2. On the server the fallback to `.env` is off: if the code doesn't know whose key it is, it stops instead of
   guessing; the server refuses to start beside a `.env` file.
3. The browser never tells the server where files are. It says "question 12 of bank 3", and the server checks it is
   yours. Today a saved edit trusts a folder path sent back from the page; that goes.
4. The Concierge is bound to one bank per conversation, in code.
5. Locks stop two tabs writing into one folder at once.
6. Automatic tests log in as user A and try to reach user B's things; any success fails the build.

### 7.2 What we store, and how

- **About you:** your GitHub id and name, an e-mail if you give one, your settings, a log of sensitive actions (key
  added, bank connected, data deleted).
- **Connections:** the GitHub (later Forgejo) access for your banks, your AI keys, your Moodle sites and keys, all
  encrypted.
- **Work:** each conversation with the agents (your messages, their replies, a short excerpt of their thinking, the
  drafts), kept for a set time (12 months suggested: an estimate, [LAWYER]); one row per AI request for usage and
  billing.
- **Files:** your uploads and their extracted text.
- **Cache:** a working copy of each bank, deleted after weeks idle; the real bank stays on GitHub. These copies are
  on disk, not in memory: a fresh clone of Michele's banks is 1-5 MB, an active one ~10 MB (measured 2026-10-05), so
  1,000 users with 3 banks each is ~30 GB of disk before eviction. Memory goes to what runs: the server (~95 MB),
  the STACK-API (~225 MB idle), each git command (8-28 MB for under 2 s), each open conversation (10-20 MB, an
  estimate), the planned virus scanner (3-4 GB, the biggest), and a Moodle sync's clone held in memory while it
  runs. 10 users fit easily on one 8 GB server; 100 fit but tightly with the scanner on the same machine; 1,000 need
  a bigger one or two. How many conversations run at once is not measured, so a load test comes before inviting
  authors (phase 2).
- **Never stored:** students' data, your GitHub password, the bank itself.
- **How:** a Postgres database on IDEMS's infrastructure, encrypted on disk; keys and tokens encrypted a second time
  with our own master key, kept outside the database and its backups; an encrypted nightly backup elsewhere.
  Deleting your account deletes all of it.

GDPR: designed for it (EU hosting, minimal data, no student data, encryption, real deletion, every provider listed),
but compliant only once the paperwork is done and a lawyer has checked it: a privacy notice, a record of processing,
data-processing agreements with each provider, a legal basis for sending text to US AI providers [LAWYER]. The Moodle
part adds personal data (Moodle addresses, usernames, keys) the notice must mention.

## 8. Hosting and running it

### 8.1 On IDEMS's servers

The product is IDEMS's, and IDEMS runs the servers *(decided)*, so hosting goes on IDEMS's infrastructure
instead of the providers the research compared. The minimum hosted system: one server running FastAPI with the
conversations as threads inside it (decision 26), a managed Postgres, a private storage bucket for uploads, the STACK
server, error reports and an uptime check, all in the EU. Separate run workers come at more than about 5 conversations
at once (estimate) or with a second machine. The cost of threads: one crash ends every conversation; one process holds
every active user's decrypted keys; deploys happen at a quiet hour.

**Questions for IDEMS**, before phase 2:
1. Which cloud (the STACK server is on Google Cloud Run), and can we have a managed Postgres with restore to any
   minute, in the EU?
2. The STACK server: which STACK version, how much test traffic it can take (each build makes several checks), and
   whether it can stay awake (it seems to sleep when idle).
3. A fixed outgoing internet address for Moodle traffic, kept across rebuilds (Moodle admins will allow only that).
4. Error reports: Sentry EU (account data in the US) or something self-hosted (decision 35).
5. Backups and the restore drill (decision 23); who holds the master key's offline copy (decision 24).
6. Deploys: only versions whose tests passed; Claude Code gets a limited account, never the deploy account.
7. Intel/AMD servers only: the STACK containers are built for nothing else (measured).

### 8.2 Running it

About 0.5-1 session a week once hosted (estimate). Only Michele (or IDEMS): the master key in an emergency, content
reports, breaches. Errors are reported without request bodies, tested with a fake key.

## 9. Money: cost per user and payments

**Direction (Michele, 2026-10-04):** users pay an initial amount to use the system, then pay per token. Recommended
form: the fee (one-off or yearly, to decide), then **prepaid credit**, topped up like a phone card and used per token.
Nobody runs up a debt, and a conversation stops cleanly before its next request when credit runs out (the balance is
not shown during a run; the cost appears after). Credit must sell at about twice the raw AI cost, per model class, to
cover fees, tax and failed runs. Recommended too: keep **"bring your own key"** as an option (fee only, no per-token
charge), for model-agnosticism and for authors who already have keys. Per-token billing means we provide model
access, which needs a lawyer's reading of the providers' resale terms [LAWYER] and a merchant of record (a company
that sells in its own name and handles VAT worldwide, about 5-7 % of each sale) [ACCOUNTANT].

From [review_resolution.md](webapp/review_resolution.md) part 6:

| Input | Figure | Tag |
|---|---|---|
| Claude Sonnet 5 and 5.5 | $2 in, $10 out per million tokens | price page, re-checked (https://platform.claude.com/docs/en/about-claude/pricing) |
| Opus 5.5 · Opus 4.8 · Haiku 4.5 | $4/$20 · $5/$25 · $1/$5 | price page, re-checked |
| Grok 4.6 | $2/$6 below 200K input tokens, $4/$12 above | price page (https://docs.x.ai/docs/models) |
| One question, Grok 4.6 + Haiku | median $0.575 (5 runs) | measured |
| One question, Sonnet 5 + Haiku | about $1.55 at $2/$10 (logged $2.30 at the code's wrong $3/$15) | measured × price page |
| One question, DeepSeek or OpenRouter | not measured | UNVERIFIED |
| Extra for crashes and redos | ×1.3 (×1.62 in one measured case) | estimate |
| Grok reasoning possibly uncounted | +10-60 % (decision 6) | estimate |

**AI per active author a month** (estimate: light 5 questions, typical 20, heavy 80): Grok 4.6 about $0.75 a question
→ $3.7 / $15 / $60; Sonnet 5 about $2.00 → $10 / $40 / $160; Opus 5.5 about 2× Sonnet (a price ratio, not measured)
→ $20 / $80 / $320. Hosting cost depends on IDEMS's infrastructure (to ask IDEMS). Break-even on credit: about
$1.30-1.80 a question on Grok 4.6, $3.30 on Sonnet 5, $6.60 on Opus 5.5 (estimates; inputs for IDEMS's accountant,
not prices).

## 10. Decisions

Numbers are kept from the first version, so the review commit (`1c914eb`) still lines up.

### 10.1 Decided by Michele on 2026-10-04

- **2** Phase 1 builds the guided design's screens, mockup first, not a React copy of Streamlit.
- **3** Streamlit gets no new end-user features; it stays the dev tool.
- **4** Review: buttons for clear-cut decisions (Add to bank, Keep as draft, Discard), checked by our server; *Ask for
  changes* as free text in the chat.
- **5** Fix the Sonnet 5 price in `agents/pricing.py:51` ($3/$15 → $2/$10, re-checked 2026-10-03; wrong since commit
  `3e3fc30` of 2026-09-03), with its test; add Sonnet 5.5 and Opus 5.5; re-price the 99 logged rows since then.
- **6** Check Grok's reasoning tokens: Michele reads the xAI console's spend for 1-2 Oct; Claude compares it with the
  journal (no cost).
- **7** No silent defaults on anything touching Michele's rules or agnosticism; the 12 technical defaults in the
  appendix are approved, except "billing per workspace", which waits for decision 25 now that there are no teams.
- **8** New prompt lines co-written, in phase 0, before the first billed API run.
- **9** One conversation per tab, listed under "My conversations".
- **10** Setup pre-selects "Use a bank I already have"; "Start a new bank" is also offered (§3.3).
- **11** "Bank", and always "Moodle's question bank" in full.
- **13** Move existing banks later.
- **14-19** As §4.1-4.2: Bring as a draft; send records straight to main; one link per bank; no send while a record
  awaits approval; Add to bank and sync never overlap; only people start syncs.
- **20 b** A public bank: a strong warning with "I understand", not a refusal.
- **36 b** The Questions page reads Moodle's status when opened, at most once a minute per link (reading, not
  syncing).
- **38** *Start planning* (and *Start working on this*) count as asking for a draft; the button says so.
- **New:** agents optional everywhere; IDEMS product, hosted on IDEMS's infrastructure (IDEMS); uploads in this batch;
  "start working" flagged in GitHub as a user action; users are "authors"; no log file in banks the web app writes;
  initial fee plus per-token payment; this batch is the UI.

### 10.2 Decided later the same day

- **1** The guided design (called teacher_first in the detail files) is the base: newcomers to STACK first, a natural
  switch for experts (expert view then; simple and full view since 2026-10-05, §3.1). The conversation-first
  arrangement is compared in the mockup (§3.6).
- **12 (a)** Banks that sync keep gitsync's shape; banks that don't are free of it (gitsync itself became optional,
  2026-10-06).
- **39** No teams feature of our own.
- **40** "Request" and "AI author" on screen.

Still open for the mockup: the conversation-first arrangement (built in the mockup as a switch on the question
page; judged in the mockup review or by Michele).

### 10.2b Decided 2026-10-05, after Michele tried the mockup

- **1 (revised)** Expert view is replaced by a simple view (the default: bank, questions, a blank chat) and a full
  view (§3.1).
- A **quick change** for small AI edits: no plan, no build loop, keep or undo (§3.3).
- **Materials** (Michele, revised 2026-10-05): every file is its owner's, and they choose, bank by bank, whether it is in
  that bank and who sees it there: everyone working on the bank, or only them. One file can be private in every bank,
  in two banks, or in none yet; the assistants read a file only in a bank it is in; a colleague's shared file can be
  used there or copied, not moved. This replaces "the bank's folder + your private files" and the first round's "for
  one bank or for all". It favours storing files once in a store of ours, linked to banks, over copying them into
  each bank's git repo (still open, below).
- **Phones** are not a goal; desktop first, tablet not broken (§3.6).
- **43** Getting around by chat: the assistants get "show the user X" tools that only move the page (a question, the
  editor at a section, a filtered list, a request, a draft), never change anything (plan principle 2). The Concierge
  also gets a short note on the interface, only the essentials, written once the interface is finished (Michele).
- **Languages** (Michele): Italiano, English, Deutsch, Kiswahili, Français, 日本語, for the app and for questions, each
  named in itself. A question can be in several (STACK's language blocks take any language code). The app's own
  words then need a translation per language, checked by someone who speaks it, and Japanese needs a font that has
  its characters (IBM Plex Sans JP is the family's own).
- **Back to the previous page** (Michele): every page has its own address, so the browser's Back works; every page
  below the top level also has a back link naming the page you came from (the page's parent when you arrived
  directly), and it goes back through the same history, so the two never disagree.
- **The mark** (Michele): one row of tiles making an arch, a bridge (made rounder and taller on 2026-10-05), instead of the three stacked bars.
- **The editor's layout** (Michele: "I like your recommendation and I like the chat as a drawer"): the form on the
  left; on the right the live preview on top and the chat with the AI author below, either one foldable. A Layout
  menu switches to three columns (for wide screens; under 1440 px the chat drops under the preview) or to the chat as
  a drawer that slides in from the right below the editor's header, so Check, Save and Add to bank stay in reach.
  The preview and the chat can each open in their own window (for a second screen), the same app at its own address,
  kept in step with the main window, which owns the unsaved edit; closing the window brings the pane back. The
  layout is remembered.
- **44** The Concierge advises on tidying a bank (§3.1). Pipeline side: a read-only "bank check" tool built on
  `read_all_question_files()` (two git calls for the whole bank), one line per question plus the facts; today's
  `survey_bank` returns file paths only. The prompt line is written with Michele.

- **45** *(decided 2026-10-06: one view, "at least for the moment")*. History: Michele, later on 2026-10-05: "I'm no
  longer convinced we need the 2 views", then "for now let's keep the 2 versions, but we'll work on this later, maybe
  in the next ultracode phase". The shape to build (Claude's recommendation, taken as the default unless Michele
  changes it): one view, built from the simple one, where what the full view adds appears only where it has something to show:
  idnumber and tags on every row; Drafts and Requests tabs only when the bank has any; Materials in your menu and
  beside the paperclip; ticks behind a *Select* button; the model menu in Settings; Ctrl+K with no button; technical
  names a Settings switch, off.
- **46** A local version for people who already work in git (Michele, 2026-10-05: "why don't we have local copies
  for each user? ... most likely users will already have local versions of their banks"). Teachers first, per the
  plan, mostly have no git clone; a web page can't run git, the agents or STACK; and writing to a local folder from
  a browser works in Chrome, Edge and Opera only (the File System Access API), not Firefox or Safari. People with
  clones (Michele, a colleague, gitsync users) already have a local version: today's Streamlit tool and the terminal,
  meeting hosted users on GitHub as drafts and requests. **rec:** keep it that way for now; the web service stays
  the product. Letting the new web app also run on your own computer, on your own clones, would change two
  approved technical defaults (it always runs hosted and keeps its own copies: review_resolution.md A12.1, A12.6),
  so it is a later, separate decision. A downloadable app for teachers: not before phase 2, and only if authors
  ask for offline use or an institution can't send its questions through IDEMS's server; installing STACK's own
  server (2.4 GB) and supporting installs are the hurdles.
- **41** **Flag (model-agnostic).** Images in the chat. The pipeline sends text only today, and not every model in the
  registry reads images (gpt-oss-120b, for one, is text-only). **rec:** turn an image into text once, when it is
  attached (a vision model writes the text and LaTeX, the author checks it), so every agent stays text-only and any
  model works; only that one step needs a model that reads images. **b:** send the image itself to agents whose model
  reads images, and fall back to (rec) for the others: better for diagrams, but behaviour then depends on the model.
  **Settled 2026-10-12 (Michele): rec**, built in `agents/attachments.py` (log of that day). Materials settled the
  same day: shared ones in each bank's `materials/` folder, private ones on the person's computer.
- **42** Several questions at once: to think through with Michele (his words: "we need to think about this"). On the
  table: a set from one request or material, built one by one as separate drafts; and one change to many ticked
  questions as one draft (reverses "no bulk edits", §2).

### 10.2c Decided 2026-10-06, after the meeting with two IDEMS colleagues

- **47** The four foundations of §5.1 (workspaces, one permission check, runs as jobs, login beyond GitHub) go into
  the first build (Michele: "put the cheap insurance in the plan").
- **45** One view, at least for the moment (§3.1, §10.2b).
- **Priorities** (log 2026-10-06; top of `TODO.md`): high, the case study with the new interface and PreTeXt
  examples, hosting (IDEMS), and PreTeXt textbooks inside the interface; later, teamwork with roles, institutions as
  customers, grants; low, batches of questions (decision 42) and quizzes.
- **Reopened, to settle before phase 2, not now:** 21 (school teachers rarely have GitHub; institutions want their
  own logins), 25 (institutions, not single authors, are the likely customer: the code open, IDEMS selling hosting
  and support), 39 (teamwork with roles is wanted; mirroring GitHub's roles is "probably not sufficient").

### 10.3 Before hosting (phase 2), mostly with IDEMS

- **21** **Flag (repo-agnostic).** Authors without GitHub? **rec:** require GitHub at launch, said plainly; count
  drop-off without analytics. **b:** e-mail login with an IDEMS Forgejo as the bank home (we hold their data).
- **22** Hosting: on IDEMS's infrastructure *(decided)*; the details with IDEMS (§8.1).
- **23** Where the restore drill runs. **rec:** on the production side, decrypting only a fake key.
- **24** Who holds the master key's offline copy. **rec:** Michele and IDEMS.
- **26** Conversations as threads in the web process for invited users. **rec:** yes; separate runners at the §8.1
  trigger.
- **27** Forgejo: OAuth2 for login; a pasted key limited to chosen repos for repo access (rec), or OAuth2 for both
  (whole-account access).
- **28** **Flag (repo-agnostic).** Codeberg for banks? **rec:** no: its terms allow private repos only for free
  software or "really small & personal stuff" (https://codeberg.org/codeberg/org/src/branch/main/TermsOfUse.md).
- **34** **Flag (repo-agnostic).** Sub-issues on Forgejo: **rec:** a "Part of #N" line plus a Forgejo dependency.
- **35** Error reports: Sentry EU or self-hosted (with IDEMS).
- **37** **Flag (house rules).** May other authors change penalty 0 and follow-through full marks for their own
  questions? **rec:** yes, as editable defaults that start at Michele's values.

### 10.4 Before customers (phases 3-4)

- **25** Payments: initial fee plus prepaid per-token credit *(direction decided)*. **rec:** also keep "bring your own
  key" (fee only). Open: one-off or yearly fee; credit prices per model class [ACCOUNTANT]; resale terms [LAWYER].
- **29** Legal form: IDEMS *(decided)*; IDEMS's lawyer and accountant answer the marked points.
- **30** **Flag (model-agnostic).** Embedding model for meaning-based search. **rec:** keyword search first (this
  batch); then a small retrieval test (cents, with Michele's go); lean to a self-hosted open model (fully agnostic,
  data stays with us; it fits Michele's 2026-08 requirement for the retired RAG, "open-weight and API-key-free",
  `log/2026-08.md:331`). **b:** a paid provider (data leaves). **c:** authors' own keys (Anthropic has no embeddings).
- **31** **Flag (model-agnostic).** DeepSeek and data location. **rec:** metered: through a non-China host with no
  retention; own keys: the direct address with a plain warning [LAWYER].
- **32** **Flag (model-agnostic).** Marking questions as AI-made (an EU AI Act duty from launch [LAWYER]). **rec:** our
  own mark after generation (a provenance comment plus a removable `ai-assisted` tag); vendors can't be relied on.
- **33** Merchant of record [ACCOUNTANT]: Stripe Managed Payments or Paddle, chosen with IDEMS's accountant.

**Also open, lower stakes**, asked when their phase starts: hand edits to the bank need one confirm (follows from
principle 1; rec yes); local Postgres from phase 1 (rec yes); paste a Moodle address instead of a course picker (rec
yes); proposing gitsync improvements upstream, such as a function listing courses (Michele opens that conversation);
the Concierge bound to one bank (rec yes); whether agents answer in the author's language;
transcript retention; the product name.

### 10.5 Appendix: the approved technical defaults (decision 7)

The preview's MathJax stays on 2.7.9, self-hosted · STACK images upgraded only after a regression run of the
reference questions and the bank's question tests · login lasts 7 days idle, 30 at most, with re-login before keys,
repos or deletion · Unix line endings in working copies · no paid PyMuPDF licence for reading PDFs · idle working
folders removed after 14 days, bank copies after 60 · "Materials" as the name · no storage charges · gitsync tagged
releases only, the newest two · companion notes on linked banks in a `.stack-agents/` folder outside `top/` · Moodle
only on https, port 443, in v1. ("Billing per workspace" waits for decision 25.)

---

## 11. Customer-ready checklist, short version

158 items in full, plus the review's additions and six Moodle items: [checklist.md](webapp/checklist.md). Orientation,
not legal or tax advice; IDEMS's lawyer and accountant decide.

**Before the first paying customer**
- *Who sees users' data:* AI providers (Anthropic, 30-day deletion; xAI, US only; DeepSeek, data reportedly in China,
  official text UNVERIFIED; OpenRouter); GitHub; IDEMS's hosting; error reports; e-mail; the merchant of record; the
  author's own Moodle. A public "Who sees your data" page.
- *GDPR* [LAWYER]: §7.2.
- *No student data,* still true with sync (§4.5); any feature reading results reopens the privacy assessment first.
- *EU AI Act from launch day* (Article 50 applies since 2 August 2026): "this is AI" on every agent message; a
  machine-readable mark on generated questions (decision 32) [LAWYER]; a one-page note on the models' limits.
- *Accessibility:* WCAG 2.1 AA as the floor, 2.2 AA as the target; an accessibility statement; whether the European
  Accessibility Act covers us [LAWYER].
- *Tax:* a merchant of record (decision 33) [ACCOUNTANT].
- *Uploads and copyright* [LAWYER]: the user confirms their rights; a public "Report content" route (the Digital
  Services Act's notice-and-action) before any outside upload.
- *Terms of use* [LAWYER]: "AI drafts can be wrong, check before students use them"; a liability cap; the EU 14-day
  withdrawal right; the own-key clause.
- *Operations:* a practised restore; a 72-hour breach plan [LAWYER]; off switches, including "pause all Moodle
  syncs"; account deletion deletes everything.
- *Name:* a trademark search, including how we may use "Moodle" [LAWYER].

**Before scale:** country rules before marketing there [LAWYER]; an outside accessibility audit; a penetration test.
**Later:** the formal "not high-risk" AI Act assessment before 2 Dec 2027 [LAWYER].

## 12. What we could not verify

- **Spike S1 (phase 1b):** whether a Moodle key on the author's own account reaches exactly their courses; address
  restriction and end dates on Moodle 4.1-5.2; what gitsync's question list returns; option (b) of decision 12;
  whether Moodle strips scripts from STACK text; reading a site's STACK version.
- **IDEMS:** everything in §8.1, including the IDEMS STACK server's version and capacity.
- **Phase 1:** Forgejo assignees; whether a GitHub App can create a repo in a personal account; whether a teacher's
  GitHub token works for `git push`.
- **Decision 6:** Grok's uncounted reasoning tokens.
- **The lawyer and accountant:** Article 50(2); the providers' resale terms; DeepSeek's terms; the Digital Services
  Act; Moodle trademark use; prices.
- **Measured later:** how many authors lack GitHub; screen timings (a model call: median 13.4 s, up to 310 s,
  measured over 539 calls in `experiments/pipeline_usage_journal.csv`); a session's length.

## 13. Sources

What each detail file holds, and which wins: [docs/webapp/README.md](webapp/README.md). This plan wins over all of
them where it differs (they predate Michele's review). Official web sources are linked inline above or in the detail
file that makes each claim (all accessed 2026-10-03; the IDEMS STACK server probe 2026-10-04).
