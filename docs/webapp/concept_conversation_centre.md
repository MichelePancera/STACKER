# UI concept: the conversation at the centre ("Thread and Table")

One of several competing concepts for the STACK web app. This one deliberately pushes a single angle as far
as it goes: **the conversation with the agents is the product**, and everything else (the question, its live
preview, the hand editor, the plan, the review) is something the conversation puts on the table.

Written 2026-10-03, read-only. Grounded in `ground_parity.md` (what the dev UI does), `ground_content.md`
(real sample questions, STACK-API surface), `ground_single_user.md`, `ui/prt_editor.py`, `ui/run_status.py`,
`agents/planner.py`, `agents/planned_authoring.py`.

Conventions in this document:
- **Real content** (question text, variables, PRT nodes, feedback) is quoted from the sample picks P1-P7 in
  `ground_content.md` 1.5. Where a mockup shows concrete numbers for a random question, they are **one
  possible variant worked out by hand from the question variables** (the seed that produces them is not
  known), and that is said next to them.
- **Counts, dollar amounts, dates and commit subjects in UI copy are placeholders** unless a source is cited.
- **ESTIMATE** = reasoned, not measured. **UNVERIFIED** = not checked. Code claims cite `file:line`
  (repo-relative to `C:/Users/ACER/stack-agents-michele`).
- The product has no name yet. `[App]` stands for it. Icons are described in words (no emoji in the design).

---

## 0. The concept in one paragraph

You come to `[App]` to have a working conversation with a small team that writes STACK questions for you.
The **Thread** is that conversation: you talk to the Concierge (your guide to the bank) and then the Planner
(who plans one question with you and reviews every build); the Author and the STACK checker work
*underneath*, and you see them as a live **build card** inside the thread, with their thinking, their
attempts and the checker's verdicts, and a **Stop** that is always one click away. Everything the agents
produce arrives in the thread as a **card**: a plan, a draft question, a review with the decisions only you
can make, a "saved" receipt, a download for Moodle. Any card that holds a question can be put on **the
Table**, a panel beside the thread that shows exactly one question at a time, live and interactive: try it
as a student, flip variants, read its versions, or open the Moodle-like editor and change it yourself. The
thread is also the record: every edit you make by hand, every save, every decision leaves a short card in
the thread, so the agents and you always share one story of how this question came to be. It should feel
like a great AI assistant that happens to know STACK deeply: calm, readable, one obvious next step at a
time, with the full STACK machinery one click away for the teacher who wants it.

### Core metaphor: a desk with a conversation and one question on the table

- **The Thread** (left-centre) is the conversation. It is the main surface, it is always on screen, and it
  scrolls like any chat: newest at the bottom, the composer pinned below.
- **The Table** (right) holds the one question you are looking at, in one of four views: **Try**, **Edit**,
  **Versions**, **About** (the plan and description). It slides in when a card is opened and can be closed;
  the thread never closes.
- **The Shelf** is the bank. It is not a page: it opens *on the Table* as a searchable list. Picking a
  question from the Shelf puts that question on the Table (preview only; nothing is sent, nothing is billed,
  nothing is created in the bank).
- **The context chip** sits on the composer: "Looking at: U07.02, version 3". It is literally what the agent
  will hear with your next message, and you can remove it. This is the dev UI's selection note
  (`agents/app_service.py:513-526`, parity B5) made visible.

### Navigation model: what is always on screen, and how you move

Always on screen (desktop):
1. **The left rail**: New conversation, the list of conversations (each one named after its question, with a
   state chip: Planning, Building, Waiting for you, Paused, In the bank), and at the bottom Bank (opens the
   Shelf), Library, Usage, Settings, your account.
2. **The top bar**: the current bank (a switcher), the conversation's title, and the **run pill**, which
   appears whenever any agent is working: "Author is writing the draft (attempt 2 of 3)  [Stop]". Because it
   lives in the top bar, Stop is reachable whatever is open (parity finding 2 says it is not today:
   `ui/chat_panel.py:457-468`).
3. **The Thread** with its composer.

On demand: the Table (one question), and full pages for Library, Usage and Settings (these replace the Thread
area; the run pill stays in the top bar so a running build is never out of reach).

How you move:
- **Within a conversation**: scroll the thread; click any question card's "Try it" / "Edit" / "Versions" to
  put it on the Table. A small **outline** button at the thread's top right lists the cards in this thread
  (Plan, Build 1, Review 1, Build 2, Saved) to jump between them in a long thread.
- **Between conversations**: the left rail. One conversation = one sitting with the agents, normally about
  one question (the Concierge can still touch several; the rail shows the latest question's name).
- **To the bank**: Bank in the rail, or `@` in the composer, or Ctrl+K (a quick finder for questions,
  files and conversations).
- **Keyboard**: Ctrl+K finder; Ctrl+Enter send; **Ctrl+. stop** (Cmd+. on Mac), documented in the run pill's
  tooltip; Ctrl+\ toggle the Table; Esc closes a dialog, never stops a run (too easy to hit).

---

## 1. The frame (desktop ~1440 px)

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ [App]   Bank: Linear algebra - Trieste ▾      Factorise a monic quadratic         ( ● Author is writing the draft  [Stop] )│
├──────────────────┬─────────────────────────────────────────────────┬──────────────────────────────────────────────────┤
│ + New            │ THE THREAD                            [outline] │ THE TABLE                                        │
│   conversation   │                                                 │ Factorise a monic quadratic                    ✕ │
│                  │  (Concierge) …                                  │ Draft 1 · not in the bank yet    no idnumber     │
│ Search      ⌘K   │  (You) …                                        │ ┌─────┬──────┬──────────┬───────┐                 │
│                  │  ─── The Concierge handed you to the Planner ── │ │ Try │ Edit │ Versions │ About │                 │
│ TODAY            │  (Planner) …                                    │ └─────┴──────┴──────────┴───────┘                 │
│ ● Factorise a    │  [ PLAN card ]                                  │                                                  │
│   monic quadr.   │  [ BUILD card, live ]                           │   (the question, live: see S4)                   │
│   Building       │                                                 │                                                  │
│ ○ U07.02 plane   │                                                 │                                                  │
│   In the bank    │                                                 │                                                  │
│ EARLIER          │                                                 │                                                  │
│ ○ U09.08 Gram-   │                                                 │                                                  │
│   Schmidt  Paused│ ┌─────────────────────────────────────────────┐ │                                                  │
│                  │ │ To: Planner ▾          Looking at: Draft 1 ✕│ │                                                  │
│                  │ │ Message the Planner…                        │ │                                                  │
│ Bank             │ │ [@ question] [+ file]          [Send]     │ │                                                  │
│ Library          │ └─────────────────────────────────────────────┘ │                                                  │
│ Usage            │                                                 │                                                  │
│ Settings         │                                                 │                                                  │
│ (MP) Michele  ▾  │                                                 │                                                  │
└──────────────────┴─────────────────────────────────────────────────┴──────────────────────────────────────────────────┘
   rail 232 px          thread 560-720 px (720 when the Table is closed,        table 560-760 px, divider draggable
                        centred with wide margins)
```

**Tablet (~800 px):** the rail collapses to a 56 px icon strip (New, Conversations, Bank, Library, Usage,
Settings; labels as tooltips, the conversation list opens as an overlay drawer). The Table becomes a
**full-height sheet** that slides over the thread from the right, 92% of the width, with a "Back to the
conversation" handle on its left edge and the run pill repeated in its header. The composer stays pinned.
Only one of Thread / Table is readable at a time, which is the main tablet cost of this concept (section 8).

**Phone:** not a target. The thread and Try view work at 360 px; Edit shows "The editor needs a larger
screen" with a "Try it" fallback. (Stated so nobody discovers it by accident.)

---

## 2. The thread's vocabulary: every kind of thing that can appear in it

The thread is a typed list of items, not a stream of text. Each item maps to records the service already
emits (parity section 2, "Events"); where it does not, the gap is named.

| Item | What it looks like | Source today |
|---|---|---|
| **Agent message** | Avatar + name ("Concierge", "Planner"), text, timestamp on hover. Author replies never appear as bubbles (they live in the build card, reduced to their human part); Retriever never appears by name. | `message` events; display rules `ui/chat_panel.py:66-117` |
| **Your message** | Right-aligned, plain. If a context chip rode with it, a small "while looking at U07.02 v3" line above. | `user/message`, `interface/selection_note` |
| **Thinking strip** | One line under the agent's name: "Planner is thinking" with the last line of thought fading in; click to expand to the full text (scrollable, capped). When the agent finishes: "Thought for 18 s · Show". | `thinking` events; live text `AgentRun.live_thinking()` (`agents/app_service.py:222-228`) |
| **Handoff divider** | A thin rule with a label: "The Concierge handed you to the Planner for 'Factorise a monic quadratic'". | Planner start / `navigation` records |
| **Status line** | Small muted text, no bubble: "Looked through the bank: 17 questions", "Opened a draft for this question". Only in plain words (no raw tool input, unlike `ui/chat_panel.py:306`). | `status`, `tool_call` via the plain-words table `ui/run_status.py:38-76` |
| **Question card** | Title, version badge, idnumber, tags, a two-line rendered excerpt, buttons Try it / Edit / Versions. | any record carrying `xml` (parity E1) |
| **Plan card** | The plan's sections as a readable list, each tagged Fixed or Open to change, plus "Build this" / "Change something". | Planner's plan message + `finalize_plan` |
| **Build card** | The live progress of a build (section 5): attempts, steps, the checker's verdicts, the Author's thinking, Stop. Collapses to one line when done. | `round_start`, build steps (`ui/run_status.py:66-76`), `check_failed/passed` |
| **Pause card** | "Build 2 starts next, with the change you just agreed. [Continue]". | `build_round_pause` (`agents/planned_authoring.py:615-686`) |
| **Review card** | The Planner's review: what was checked, what differs from the plan, the questions only you can settle, and the decision buttons. | Planner review message + build result's qtest observations (`agents/retrieved_authoring.py:213-224`) |
| **Your-edit card** | "You edited by hand: question text, PRT prt_ans1. Saved as draft 3." with "Show changes". | `user/human_edit` (`agents/human_edit.py:224-242`) |
| **Receipt card** | "Put in the bank as version 1" / "Saved as a draft" / "Downloaded for Moodle", with the next useful action. | `pr_merged`, `human_edit`, export |
| **File chip** | Under a message: "Read: Cap9_metodi.pdf, pages 3-4". | **Gap**: no file events exist yet (D9 not built) |
| **Error card** | Plain-words problem + one way out + "Technical details" folded. | `error` event + `describe_crash` (`ui/run_status.py:134-184`) |
| **End card** | "This sitting is over. U07.02: put in the bank." + "Start a new conversation". | `finished` + `describe_session_ending` (`ui/run_status.py:189-207`) |

Rules for the thread:
- **Older cards go quiet, not stale.** When Draft 2 exists, Draft 1's card greys its buttons to "Older draft
  · Show anyway". A plan card superseded by a revised plan says "Replaced by the revised plan below".
- **One live card at a time.** Only the newest build card animates; it is also **pinned** to the bottom of
  the thread (just above the composer) while it runs, so you never scroll to find progress.
- **Machine text never appears raw.** No XML, no tool-input dicts, no `[[interface-navigation]]` markers.
  "Show the STACK code" exists only inside the Edit view's per-section "Show as text" for experts.

---

## 3. The screens

Each screen: wireframe, the one primary action, real copy, and the tablet adaptation.

### S1. Sign in

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                                                                          │
│                                 [App]                                                    │
│                  Write STACK questions with an AI team that checks its work.             │
│                                                                                          │
│                     ┌──────────────────────────────────────────┐                         │
│                     │  [GitHub mark]  Continue with GitHub      │   ← primary            │
│                     └──────────────────────────────────────────┘                         │
│                     ┌──────────────────────────────────────────┐                         │
│                     │  Continue with Forgejo     (coming later) │   ← disabled, honest   │
│                     └──────────────────────────────────────────┘                         │
│                                                                                          │
│        Signing in only tells us who you are. You choose which question banks we can      │
│        open in the next step, and you can change that at any time.                       │
│                                                                                          │
│                        Terms · Privacy · What we store                                   │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

Primary action: **Continue with GitHub**. States:
- Working: "Waiting for GitHub…" (button spinner; the page stays).
- Cancelled on GitHub: "You cancelled on GitHub. Nothing was connected." + the same button.
- Error: "GitHub didn't answer. Try again in a moment." + Try again.
- Identity is kept separate from bank access (D7): this screen never asks for repository permissions.

Tablet: same, single column.

### S2. First-visit setup (three short steps, in the thread's place)

The setup is a **checklist card in an otherwise empty thread**, not a wizard of pages, so the product's
shape (a conversation) is visible from the first second. The Concierge's greeting appears only after step 2.

```
┌───────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ [App]                                                                                    (MP) Michele │
├──────────────────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                                      │
│     Welcome, Michele. Two things before the agents can help, and you can look around in between.      │
│                                                                                                      │
│     ┌────────────────────────────────────────────────────────────────────────────────────────────┐   │
│     │ ✓  1  Signed in as @michelepancera                                                          │   │
│     ├────────────────────────────────────────────────────────────────────────────────────────────┤   │
│     │ ●  2  Connect a question bank                                                               │   │
│     │       A question bank is where your questions live: one online folder that keeps every      │   │
│     │       version of every question, so nothing is ever lost and colleagues can work on it      │   │
│     │       with you. Technically it is a Git repository (on GitHub today), and it stays yours.   │   │
│     │                                                                                            │   │
│     │       [ Choose a repository on GitHub ]     I don't have a bank yet: [ Create one ]         │   │
│     ├────────────────────────────────────────────────────────────────────────────────────────────┤   │
│     │ ○  3  Choose how the agents get their AI                                                    │   │
│     └────────────────────────────────────────────────────────────────────────────────────────────┘   │
│                                                                                                      │
└──────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Step 2, every state:
- **Choosing**: opens GitHub's own "install the app on which repositories?" page in a new tab (the GitHub App
  install flow, D7). The card says "Finish on GitHub, then come back here. This page will notice."
- **Checking a repository**: "Looking inside linear-algebra-stack…" then one of:
  - "Found 17 questions. This is your bank 'Linear algebra - Trieste'. [Rename]" (count is a placeholder).
  - "This repository is empty. We'll set it up as a bank when you save your first question."
  - "This bank is kept in step with Moodle by the Git sync plugin. You can add and edit questions here; deleting
    and renaming are done in Moodle." (the gitsync layout, CLAUDE.md "Two layouts").
  - "This repository has files we don't recognise as questions. Use it anyway as an empty bank, or choose another."
- **No write access**: "You can read this repository but not change it. You can browse and try its questions;
  to save, ask its owner to give you write access." [Use it read-only] [Choose another].
- **Create one**: "Create a new private bank called [stack-questions] in [your account ▾]" [Create]. Working:
  "Creating your bank…". Done: "Created. It's empty; your first question goes in when you save it."
  Error: "GitHub didn't let us create it (your organisation may not allow apps to create repositories). Create
  an empty repository on GitHub yourself, then choose it here." [Open GitHub] [Choose a repository].
  **UNVERIFIED**: whether a GitHub App can create a repository in a personal account; see Flags.
- **Several banks**: "Add another bank" appears once one is connected; banks are managed later in Settings.

Step 3, two variants (the server decides which the user sees; both designed so pricing can stay open):

```
 BRING YOUR OWN KEY                                           AI INCLUDED (metered)
 ┌────────────────────────────────────────────────────────┐  ┌───────────────────────────────────────────────┐
 │ ●  3  Add an AI key                                    │  │ ●  3  AI is included in your plan             │
 │   The agents run on an AI model from a provider you    │  │   The agents' AI use is measured and shown in │
 │   choose, and the provider bills you directly.         │  │   Usage. Nothing is charged yet: payments are │
 │                                                        │  │   not switched on.                            │
 │   Provider  [ Anthropic                    ▾ ]         │  │                                               │
 │             (Anthropic · xAI · OpenAI-compatible…)     │  │   [ Start ]                                   │
 │   Key       [ paste your key                    ]      │  │                                               │
 │                                                        │  │   I'd rather use my own key ›                 │
 │   [ Check and save ]          Skip for now ›           │  └───────────────────────────────────────────────┘
 │                                                        │
 │   We encrypt your key and never show it again,         │
 │   not even to you. Replace or delete it in Settings.   │
 └────────────────────────────────────────────────────────┘
```

Key states (BYOK):
- Checking: "Checking the key with Anthropic… (one tiny request; your provider may count it)".
- Works: "Works. Saved and encrypted." The field empties and becomes "Anthropic key · added today".
- Refused: "Anthropic refused this key. It may be mistyped, expired or revoked. Copy it again from your
  Anthropic account and paste it here."
- Can't reach the provider: "We couldn't reach Anthropic to check the key. [Try again] [Save without checking]".
- Skip: "You can browse your bank, try questions and edit them by hand without a key. The agents need one;
  we'll ask when you first write to them."
- "OpenAI-compatible…" reveals "Service address" and "Model name" fields (advanced; see Flags on SSRF).

Done: the checklist collapses to one line "Set up: bank 'Linear algebra - Trieste', Anthropic key" and the
Concierge's greeting appears below it (S3).

Tablet: the card fills the width minus 24 px gutters.

### S3. Home: a new conversation (empty thread)

```
┌──────────────────┬──────────────────────────────────────────────────────────────────────────────────────┐
│ + New            │                                                                                      │
│   conversation   │     (Concierge, compass icon)                                                         │
│                  │     Hi Michele. You have 1 bank: Linear algebra - Trieste. Ask me what's in it or    │
│ TODAY            │     what's unfinished, or tell me what you want to work on: a new question, or one   │
│ (none yet)       │     you already have.                                                                │
│                  │                                                                                      │
│                  │     ┌────────────────────┐ ┌──────────────────────────┐ ┌───────────────────────────┐│
│                  │     │ Write a new        │ │ Improve a question       │ │ Make a question from      ││
│                  │     │ question           │ │ from my bank             │ │ one of my files           ││
│                  │     └────────────────────┘ └──────────────────────────┘ └───────────────────────────┘│
│                  │     Or browse your bank: it's free and sends nothing to the agents. [Open the bank]  │
│                  │                                                                                      │
│                  │                                                                                      │
│ Bank             │  ┌────────────────────────────────────────────────────────────────────────────────┐  │
│ Library          │  │ To: Concierge                                                                  │  │
│ Usage            │  │ What would you like to work on?                                                │  │
│ Settings         │  │ [@ question] [+ file]                                              [Send]    │  │
│                  │  └────────────────────────────────────────────────────────────────────────────────┘  │
│                  │     Nothing is billed until you send a message.                                       │
└──────────────────┴──────────────────────────────────────────────────────────────────────────────────────┘
```

- The greeting is computed, not a model call (as today: `agents/concierge_session.py:100-125`, "makes no real
  agent call until the user sends something"). Its last sentence today, "Type 'stop' to abandon this session
  entirely", is dropped: Stop is a button.
- The three suggestion chips **fill the composer** with a starter sentence ("I'd like a new question about…")
  and place the cursor; they never send. Sending is always the user's act.
- Primary action: **Send**. Secondary: Open the bank (free).
- Empty bank variant: "Your bank is empty. Tell me what your first question should be about." and only the
  first and third chips.
- No key variant (BYOK, skipped): the composer is live, and on Send the message stays in the box and an inline
  card says "The agents need an AI key first. [Add a key] (takes a minute)". After adding, "Send now".

### S4. The Table: Try (live interactive preview)

The real P1 question (`on-demand/quadratic_factoring.xml`), one variant worked out by hand from its variables
(alpha = 3, beta = -2 gives b = -1, c = -6; seed unknown).

```
┌──────────────────────────────────────────────────────────┐
│ Factorise a monic quadratic (randomised)              ✕   │
│ Version 3 · in the bank · latest      no idnumber   algebra│
│ ┌─────┬──────┬──────────┬───────┐                         │
│ │ Try │ Edit │ Versions │ About │                         │
│ └─────┴──────┴──────────┴───────┘                         │
│ Variant [ 1 ▾ ]  [New variant]     Language [English ▾]   │
│ ┌──────────────────────────────────────────────────────┐ │
│ │ Factorise the following expression completely:       │ │
│ │                                                      │ │
│ │                  x² − x − 6                          │ │
│ │                                                      │ │
│ │ [ (x-3)*(x+2)              ]                         │ │
│ │ Your last answer was interpreted as follows:         │ │
│ │     (x − 3)·(x + 2)                                  │ │
│ │                                                      │ │
│ │ [ Check answer ]                                     │ │
│ └──────────────────────────────────────────────────────┘ │
│ Fill in correct answers · Start again                    │
│                                                          │
│ ▸ Worked solution (general feedback)                     │
│ ▸ Technical information                                  │
│                                                          │
│ [ Ask the agents about this question ]  [ Edit ]   ⋯     │
└──────────────────────────────────────────────────────────┘
```

After "Check answer":

```
│ │ ✓ Correct            Mark 1.00 out of 1.00          │ │
│ │ Correct answer, well done.                          │ │
```

- Primary action: **Check answer** (the STACK "Submit"). Everything else is quiet text buttons.
- Validation appears as the student types (debounced, as STACK does: `stackapicalls.js:159`, 1000 ms), through
  our server (D10). The validation sentence is STACK's own, rendered as STACK sends it (exact wording
  UNVERIFIED here; it comes from the API, not from us).
- **Variant**: a dropdown of the question's deployed variants when it has them ("Variant 2 of 5" for P5, the
  Venn question, which has 5 deployed seeds), otherwise "Variant 1 ▾" + "New variant" cycling seeds (parity E4).
- **Language**: shown only for a multilingual question (P2 U07.02 shows "Italiano / English").
- **Version badge** in the header, colour + words, never colour alone: "Version 3 · in the bank · latest"
  (green), "Version 2 of 3 · not the latest" (amber), "Draft 2 · not in the bank yet" (blue), "Your unsaved
  edit" (violet) (parity E6).
- **Technical information** (folded): seed, question note, each input's teacher's answer, the teacher's
  answers' score per PRT, with a red line if it is below full marks (parity E7).
- **Ask the agents about this question**: puts the context chip on the composer and focuses it. It sends
  nothing (rule: looking is never asking).

States:
- Loading: the previous render stays and cross-fades when the new one is ready (parity E3); first load shows a
  grey skeleton of three lines and an input box.
- The question doesn't build: "This version doesn't build in STACK, so it can't be tried. STACK says:
  «Error(s) in question-variables: …» [Open in the editor]". (The proxy must show STACK's real message; today's
  browser preview can't read it: `ground_content.md` 2.3.)
- Unparseable XML: "This file isn't a readable STACK question." (never STACK's fake "Default question",
  `ground_content.md` 2.3).
- Checker down: "The live preview isn't available right now: our STACK checker isn't answering. The question
  itself is fine. [Try again]" (and the editor still works).
- Matrix and Parsons inputs, JSXGraph: rendered by STACK's own widgets in a sandboxed frame (parity E2).

Tablet: the sheet layout from section 1; Variant and Language move into a "⋯ Options" row to keep the
question at full width.

### S5. The Shelf: browsing a bank (on the Table)

```
┌──────────────────────────────────────────────────────────┐
│ Bank: Linear algebra - Trieste ▾                   ↻   ✕ │
│ [ Search questions, idnumbers, tags…                  ]  │
│ Tags: [all ▾]   Show: [everything ▾]                      │
│ ──────────────────────────────────────────────────────── │
│ U3.08  Ax=0 admits non trivial solutions                 │
│        no idnumber · parsons, proof            v4 · 08 Sep│
│ U06.13 Determine parameter for invertible matrix         │
│        no idnumber                             v2 · 19 Aug│
│ U07.02 Determine a cartesian equation of the plane       │
│        TS.AL.U7.02 · plane                     v3 · 30 Sep│
│        ● Draft in progress (with the Planner, 2 Oct)      │
│ U09.08 Bilinearity Orthonormal basis                     │
│        no idnumber                             v5 · 19 Aug│
│ …                                                        │
└──────────────────────────────────────────────────────────┘
```

- One row per question (path title · idnumber or "no idnumber" · tags · latest version and date), as in the
  dev UI's question dropdown (parity B2). A row with an open draft says so in words.
- Click = **preview** (the Table switches to Try for that question). Nothing is sent, billed or created
  (Michele 2026-09-29, `ui/navigation_row.py:37-45`). The composer gets the context chip "Looking at:
  U07.02, version 3 ✕".
- ↻ "Get the latest from the bank" (parity B3), with "Last updated 2 minutes ago" on hover.
- Empty bank: "No questions yet. Ask the Concierge for your first one, or add questions to the repository and
  press ↻." Loading: "Opening the bank…" (first open downloads the bank: about 1.7 s measured,
  `agents/app_service.py:372-377`). Error: "We couldn't open this bank: GitHub says we no longer have access.
  [Reconnect on GitHub]".
- The Shelf follows the conversation: when an agent opens or creates a question, the Table shows it and the
  Shelf highlights it, once per agent action, never snapping back a pick you made afterwards (parity B6).

### S6. The plan conversation (Thread, Table closed)

```
│  (You)  I need a factorising question for my first-year refresher: a monic quadratic with integer   │
│         roots, randomised, one answer box.                                                          │
│                                                                                                     │
│  (Concierge)  A new question in Linear algebra - Trieste, then. I'll hand you to the Planner.       │
│               Thought for 4 s · Show                                                                │
│  ──────────── The Concierge handed you to the Planner for a new question ────────────               │
│  (Planner)  Thought for 11 s · Show                                                                 │
│             Two things to settle. Should a student who writes the factors in the other order,      │
│             (x+2)(x−3), get full marks? And should the expanded form, x² − x − 6, count as an      │
│             answer? I'd say yes to the first and no to the second, since the point is to factorise.│
│  (You)  Yes and no, exactly.                                                                        │
│  (Planner)  Here's the plan.                                                                        │
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────┐   │
│  │ PLAN · Factorise a monic quadratic                                     Fixed  ·  Open to change│ │
│  │ Goal            Fixed   Students factorise a monic quadratic x² + bx + c completely.          │   │
│  │ Structure       Fixed   One part, one answer box.                                             │   │
│  │ Randomisation   Open    Two different non-zero integer roots between −5 and 5.                │   │
│  │ Checking        Open    Full marks for the factorised form in any order; no marks for the     │   │
│  │                         expanded expression.                                                  │   │
│  │ Feedback        Open    Worked solution: two numbers that multiply to c and add to b.         │   │
│  │ Tests to add            The factors in the other order; the expanded expression (no marks).   │   │
│  │ Languages               English only                                                          │   │
│  │ ─────────────────────────────────────────────────────────────────────────────────────────── │   │
│  │ Penalty 0 for wrong tries (your default)   ·   Saved to: Linear algebra - Trieste            │   │
│  │                                                                                             │   │
│  │ [ Build this ]    Change something…                                                         │   │
│  └─────────────────────────────────────────────────────────────────────────────────────────────┘   │
```

- The plan's sections are `agents/planner.py:145-155` (GOAL, STRUCTURE, RANDOMIZATION, ANSWER TESTS, FEEDBACK,
  PRT/QTEST SUGGESTIONS, REFERENCE POINTERS, ADDITIONAL LANGUAGES) relabelled for teachers ("Checking" for
  ANSWER TESTS, "Fixed / Open to change" for non-negotiable / negotiable). The plan text above was written for
  this mockup from P1's real content.
- Primary action: **Build this**. It **sends a message in your name**, visibly ("Looks good, build it."), and
  the Planner locks the plan (`finalize_plan`). "Change something…" focuses the composer with "Change the
  plan: ". The decision stays with the Planner's tool call, as today (see Flags on button-to-words).
- Reference pointers and the Planner's file reads appear as file chips under the plan card.
- Waiting for the Planner's reply: the thinking strip under "Planner" with the live last line; the composer
  says "The Planner is replying…" and its Send becomes **Stop**.

### S7. The build (Thread with the live build card; Table shows the draft as soon as there is one)

```
│  (You)  Looks good, build it.                                                                       │
│  (Planner)  Locked in. Building now.                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────┐   │
│  │ BUILD 1 · Factorise a monic quadratic                     1 min 42 s          [ Stop ]       │   │
│  │                                                                                             │   │
│  │ ✓ Picked 3 reference notes for the Author                         Show                      │   │
│  │ ✓ Attempt 1 · Author wrote a draft                                 Thought for 52 s · Show   │   │
│  │ ✕ Attempt 1 · STACK found a problem                                                         │   │
│  │     "«STACK's error text, quoted exactly»"                                                  │   │
│  │ ● Attempt 2 of 3 · Author is fixing it                                                       │   │
│  │   ┌─────────────────────────────────────────────────────────────────────────────────────┐   │   │
│  │   │ …the error says the variable … so I'll define it before using it in ta …            │   │   │
│  │   │ (live; the last few lines of the Author's thinking)                    Expand ⤢       │   │   │
│  │   └─────────────────────────────────────────────────────────────────────────────────────┘   │   │
│  │ ○ STACK checks                                                                               │   │
│  │ ○ Planner reviews the draft                                                                  │   │
│  └─────────────────────────────────────────────────────────────────────────────────────────────┘   │
│  ┌───────────────────────────────────────────────────────────────────────────┐                     │
│  │ To: Planner      The Planner is waiting for the build.         [ Stop ]   │  ← composer locked  │
│  └───────────────────────────────────────────────────────────────────────────┘                     │
```

- The card is **a checklist that fills in**: done steps get a tick, the current step a pulsing dot and the
  live thinking box, future steps a hollow circle. The wording comes from the plain-words table that already
  exists (`ui/run_status.py:66-76`: "Retriever is choosing reference sheets for the Author", "Checking the
  draft with STACK", "STACK found a problem, so the Author is having another go"), relabelled lightly
  ("reference notes"; the Retriever is not named).
- Attempts are "Attempt 2 of 3" (the Author-STACK loop's cap, `agents/authoring_loop.py:114`, MAX_ROUNDS = 3).
  A review cycle is "Build 2" (the outer plan-build-review round, `agents/planned_authoring.py:1225`, which has
  no fixed cap).
- The STACK error is **quoted exactly** (the Planner prompt itself says the engine's error is where a diagnosis
  starts, `agents/planner.py:557-559`); its fold-out shows each failing test in a short table.
- The moment STACK passes, a **question card** "Draft 1 · not in the bank yet" appears in the card, and the
  Table (if open) switches to it in Try. While the Author builds, the editor is read-only with "The Author is
  building. The editor unlocks when it finishes." (parity D3).
- **Stop** is in three places at once and they are one control: the build card header, the composer (Send
  becomes Stop while anything runs), and the top-bar run pill. Keyboard Ctrl+. anywhere.
- **No cost appears anywhere during the run** (rule, `ui/run_status.py:15-18`). Elapsed time does.

### S8. The review (Thread)

The scenario continues: build 1 passed STACK, with one test the Author added that disagreed with STACK's
marking. (The **observation below is illustrative**: it is the kind the build result lists, "mismatches on
test cases expecting less than full marks", `agents/retrieved_authoring.py:213-224`. The STACK fact behind it is
standard: P1 checks the answer with AlgEquiv (`ground_content.md` 1.5, P1: "AlgEquiv(ans1, ta)"), and AlgEquiv
accepts any algebraically equal expression, so the expanded x² − x − 6 scores 1.)

```
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────┐   │
│  │ BUILD 1 · done in 2 attempts · 2 min 12 s                                     Show steps ▸     │   │
│  └─────────────────────────────────────────────────────────────────────────────────────────────┘   │
│  (Planner)  Thought for 21 s · Show                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────┐   │
│  │ REVIEW · Draft 1 of "Factorise a monic quadratic"                                           │   │
│  │ ┌───────────────────────────────────────────────────────────────┐                          │   │
│  │ │ Factorise the following expression completely:  x² − x − 6    │  [ Try it ]  [ Edit ]    │   │
│  │ │ Draft 1 · not in the bank yet · passed STACK's checks (3 tests)│                          │   │
│  │ └───────────────────────────────────────────────────────────────┘                          │   │
│  │ What I checked                                                                              │   │
│  │  ✓ Matches the plan's goal and structure                                                    │   │
│  │  ✓ Two different non-zero roots between −5 and 5                                            │   │
│  │  ✓ Worked solution present; penalty 0                                                       │   │
│  │ Where the Author left the plan                                                              │   │
│  │  None.                                                                                      │   │
│  │                                                                                             │   │
│  │ One thing only you can decide                                                               │   │
│  │  Test 3: a student types the expanded expression, x² − x − 6.                               │   │
│  │  STACK gave full marks. The test expected none.                                             │   │
│  │  Is that what you want?                                                                     │   │
│  │    ( ) Yes, full marks is fine            (•) No, they must factorise: fix the marking      │   │
│  │                                                                                             │   │
│  │ [ Ask for changes ]   Approve and put in the bank   Leave it for later   ⋯                 │   │
│  │  Approve is off: you said test 3's marking is wrong.                                        │   │
│  └─────────────────────────────────────────────────────────────────────────────────────────────┘   │
```

- **The primary action changes with your answers.** With every question answered "yes, that's intended",
  **Approve and put in the bank** is primary. With any "no, fix it", **Ask for changes** is primary and Approve
  is disabled with the reason in words (the Planner's rule: "APPROVE requires every verdict to be 'intended'",
  `agents/planner.py:864-877`).
- The four decisions in teacher words: **Approve and put in the bank** (APPROVE: merged into the bank),
  **Ask for changes** (REJECT: another build now, keeping this draft as the starting point), **Leave it for
  later** (PAUSE: the draft stays, pick it up any time), and under ⋯ **Discard this question** (ABANDON)
  (`agents/planner.py:825-831`).
- "Ask for changes" opens a small box in the card: "What should change? (the Planner passes it to the Author)"
  pre-filled from your answers: "Test 3: the expanded form must get no marks; students must factorise." Then
  **Send to the Planner**.
- Every button **sends a visible message in your words**; the Planner records the decision with its tool, as
  today ("A decision exists only through that call", `agents/planner.py:590-592`). The receipt card that
  follows is driven by the recorded decision, never by the click.
- After **Approve**: receipt card "Put in the bank as version 1 of 'Factorise a monic quadratic'. [Download for
  Moodle] [Try it]". If the plan had additional languages, a short **Translation** build card follows, then a
  shorter review ("The translations are done. Put them in the bank?") (`agents/planner.py:597-617`).
- After **Leave it for later**: "Paused. The draft is kept; this conversation shows 'Paused' in the list. Open
  it any time and say 'carry on'."

### S9. The pause between builds (Continue)

```
│  ┌─────────────────────────────────────────────────────────────────────────────────────────────┐   │
│  │ PAUSE · Build 2 starts next                                                                  │   │
│  │ Continuing with the Author on a more careful setting, as you just agreed with the Planner.  │   │
│  │ Agents now: Planner  Balanced · Author  Careful · Concierge  Quick                          │   │
│  │                                                                                             │   │
│  │ [ Continue ]        Change settings first                                                   │   │
│  └─────────────────────────────────────────────────────────────────────────────────────────────┘   │
│  ┌───────────────────────────────────────────────────────────────────────────┐                     │
│  │ Build 2 is waiting for you to continue.                    [ Continue ]   │  ← composer replaced│
│  └───────────────────────────────────────────────────────────────────────────┘                     │
```

- Today this pause appears **only when an agent setting was just changed** for the coming round
  (`agents/planned_authoring.py:615-686`: "on the ordinary path… this now does nothing at all"). The design
  supports it wherever the run emits `build_round_pause`; a "pause before every build" preference would be a
  new product decision (see Flags).
- The composer is replaced by the Continue bar (parity C7: "the reply box asked for text nobody read").
  "Change settings first" opens the Agents & models settings as a side sheet; Continue stays available there.

### S10. The Table: Edit (the Moodle-like editor)

Real content: P3 `linear-algebra/U09.08 - Bilinearity Orthonormal basis.fields`, its 5-node PRT.

```
┌──────────────────────────────────────────────────────────────────────────┐
│ U09.08 Bilinearity Orthonormal basis                                  ✕  │
│ Your unsaved edit (from version 5)        ↶ Undo  ↷ Redo   ⋯             │
│ ┌─────┬──────┬──────────┬───────┐                                        │
│ │ Try │ Edit │ Versions │ About │       Live preview: on ▾                │
│ └─────┴──────┴──────────┴───────┘                                        │
│ ▸ Question variables                               17 lines              │
│ ▸ Question text                                    it · en               │
│ ▸ General feedback                                                       │
│ ▸ Question note                                                          │
│ ▸ Input: ans1                                      Matrix · teacher: ta1 │
│ ▾ Response tree: prt_ans1                          5 nodes · 1 mark      │
│   Question value [1]  Auto-simplify [yes ▾]  Feedback style [Standard ▾] │
│   ▸ Feedback variables (gram, spanV, orthonormal, offsum, …)             │
│                                                                          │
│   (1) ans1 = ta1 ────T──▶ =1           NODE  TEST      STUDENT     TEACHER│
│    │F                                  ─────────────────────────────────  │
│   (2) orthonormal ──T──▶ =1            ▸ 1  AlgEquiv  ans1        ta1    │
│    │F                                       T: =1 stop   F: =1 → Node 2  │
│   (3) orthogonal ───T──▶ =0.5          ▸ 2  AlgEquiv  orthonormal true   │
│    │F                                       T: =1 stop   F: =1 → Node 3  │
│   (4) col12_ok ─────T──▶ =0.4          ▾ 3  AlgEquiv  orthogonal  true   │
│    │F                                    When true   Mod [= ▾] Score [0.5]│
│   (5) col1_ok ──────T──▶ =0.25             Penalty [  ] (0, the default) │
│    │F                                      Next [stop ▾]                 │
│    ▼ =0                                    Answer note prt_ans1-3-T      │
│                                            Feedback  [it|en] "Your vectors│
│                                            are orthogonal and span V, but│
│                                            they are not normalised…"     │
│                                          When false  Mod [=] Score [ ]   │
│                                            Next [Node 4 ▾]               │
│                                          Test options [ ]  Quiet [ ]     │
│                                          [ Delete node 3 ]               │
│                                        ▸ 4  AlgEquiv  col12_ok    true   │
│                                        ▸ 5  AlgEquiv  col1_ok     true   │
│                                        [ + Add node ]                    │
│   Delete this response tree…                                             │
│ ▸ Options                                          Penalty 0             │
│ ▸ Question tests (6)                                                     │
│ ──────────────────────────────────────────────────────────────────────── │
│ ✓ Builds · checked with STACK 1 min ago   [Check with STACK]  [Save draft]│
└──────────────────────────────────────────────────────────────────────────┘
```

- **Laid out like Moodle's STACK form** (Michele 2026-09-29, `ui/prt_editor.py:8-10`): sections in Moodle's
  order with question variables first (parity D4), each **collapsed** with a one-line summary; **question
  tests together, collapsed** ("Question tests (6)").
- **PRT: one row per node.** Each row reads "Node · Test · Student answer · Teacher answer" and, beneath, the
  two branches in one line ("T: =1 stop   F: =1 → Node 2"). A row expands in place to Moodle's full node
  form: Mod, Score, Penalty, Next, Answer note (auto `prt_ans1-3-T`, `agents/prt_qtest_format.py:267-275`),
  Feedback, Test options, Quiet, Delete node. Answer tests are Moodle's 41, in Moodle's order
  (`ui/prt_editor.py:39-55`).
- Node 1's student answer reads **ans1**, not blank: the fields file omits SANS for "the input itself"
  (`ground_content.md` 1.4), and the editor must show the input name.
- **The tree graph** sits beside the rows and is live: nodes numbered from 1, true edges green and labelled
  "T", false edges red and labelled "F" (colour plus letter), the score where a branch stops (`tree_dot`,
  `ui/prt_editor.py:166-177`). Clicking a node in the tree expands its row. "Node 4 can't be reached from any
  other node" appears as an amber line when it applies (`unreachable_nodes`, `ui/prt_editor.py:144-153`).
- **Add node** adds an unconnected copy of the last node's comparison; **Delete node** makes branches into it
  stop; the last node can't be deleted ("A response tree needs at least one node: delete the tree instead");
  **Delete this response tree…** asks for a confirm tick (all as `ui/prt_editor.py:63-95`).
- **Penalty**: the Options section shows "Penalty 0" for every new question (house rule); a node's blank
  penalty shows "(0, the default)" rather than today's "default" placeholder (`ui/prt_editor.py`, branch form).
- Inputs and question tests use the keyed forms (fixed labels, dropdowns with Moodle's values, STACK's
  default as help text, "Add a line": parity D7). Typing `[[input:ans2]]` into the question text adds an
  "Input: ans2" section with a note "Added because the question text now has [[input:ans2]]" (parity D8).
- Text sections use a real code editor with colours for `[[…]]` blocks, `\( \)` maths, `{@…@}` and HTML (parity
  D5), and a "Show as text" for experts on each section (not a global switch).
- **Live validation**: the bottom bar always says whether the edit builds. "✓ Builds" / "Doesn't build: STACK
  says «…» [Go to the problem]". Live preview (on by default) updates the Try view about 300 ms after you stop
  typing; an edit that doesn't build leaves the last good one on screen with an amber "Showing your last
  edit that built" (parity D10). **Check with STACK** runs the full STACK check with the question tests
  (parity D12).
- **Undo**: Ctrl+Z / Ctrl+Shift+Z for the whole question, in change order; each section's ⋯ has "Undo in this
  section" and "Back to the last save"; ⋯ in the header has "Back to the last save (everything)" (parity D9).
- **Save draft** is the primary action. See flow 5 for what it means.

Tablet: the tree graph moves above the node rows (collapsible "Show the tree"); node rows become stacked
cards.

### S11. Save and Export (sheets over the Table)

First save on a question (explained once, then remembered):

```
┌──────────────────────────────────────────────────────────────┐
│ Save your changes as a draft                                  │
│                                                              │
│ Your draft is kept next to the bank's copy. Students and      │
│ colleagues keep seeing version 5 until you choose "Put in the │
│ bank". You can save as often as you like; every save is kept. │
│                                                              │
│ What changed:  Response tree prt_ans1 (node 3)               │
│ A note for the history (optional) [                        ] │
│                                                              │
│ [ Save draft ]   Cancel                                       │
│ ▸ For Git users: this is a commit on a branch, with a pull   │
│   request so the change can be reviewed. Open it on GitHub ↗ │
└──────────────────────────────────────────────────────────────┘
```

Export:

```
┌──────────────────────────────────────────────────────────────┐
│ Download for Moodle                                           │
│                                                              │
│ Factorise a monic quadratic · version 1 (in the bank)        │
│ File: factorise-monic-quadratic.xml  (Moodle XML)            │
│                                                              │
│ [ Download ]                                                  │
│                                                              │
│ Then, in Moodle: Question bank → Import → "Moodle XML format" │
│ → choose this file.                                           │
│ [ Open my Moodle import page ↗ ]                             │
│ (set in Settings → Moodle; we never connect to Moodle)        │
└──────────────────────────────────────────────────────────────┘
```

- The file is always the **import-safe** (expanded) form (standing rule; `agents/moodle_export.py`); the sheet
  doesn't mention this unless asked ("Why does the file look long? ›": "Moodle fills any missing setting with
  its own default, which can differ from STACK's; we write every setting out so your question imports exactly
  as you made it.").
- No Moodle import page set: the button reads "Add my Moodle import page" and opens Settings → Moodle.
- Exporting an unsaved edit or a draft: the sheet says "This is your unsaved edit, not a version in the bank."
  with Download still allowed (parity D16 exports "the question as edited, saved or not").

### S12. Library (full page, replaces the Thread area)

```
┌──────────────────┬──────────────────────────────────────────────────────────────────────────────────────┐
│ …rail…           │ Library                                                         [ + Add files ]      │
│                  │ Notes, exercise sheets and LaTeX the agents can read when you ask them to.            │
│                  │ ┌──────────────────────────────────────────────────────────────────────────────────┐ │
│                  │ │ Drop PDFs, .tex, .md or .txt files here                                          │ │
│                  │ └──────────────────────────────────────────────────────────────────────────────────┘ │
│                  │ NAME                          SIZE    STATUS                     USED IN              │
│                  │ Cap9_metodi.pdf               1.2 MB  ✓ Ready · 14 pages         2 conversations   ⋯ │
│                  │ esercizi_settimana3.tex       38 KB   ● Reading… 60%             –                 ⋯ │
│                  │ scan_lavagna.pdf              4.8 MB  ! No text found            –                 ⋯ │
│                  │                                                                                      │
│                  │ ▾ Cap9_metodi.pdf                                                                    │
│                  │   Used by:  Planner, "U09.08 Gram-Schmidt", 2 Oct: read pages 3-4                    │
│                  │             Author, same conversation, build 1: given pages 3-4                      │
│                  │   [ Use in a new conversation ]   Rename   Delete                                    │
└──────────────────┴──────────────────────────────────────────────────────────────────────────────────────┘
```

(File names are placeholders; the Perroni chapter 9 methods summary exists as a Markdown note in the bank
folder per memory, not as this PDF.)

Primary action: **Add files**. States in flow 6.

### S13. Settings (full page, tabs on the left)

```
┌──────────────────┬──────────────────────────────────────────────────────────────────────────────────────┐
│ …rail…           │ Settings                                                                             │
│                  │ ┌──────────────┐                                                                     │
│                  │ │ AI keys      │  AI keys                                                            │
│                  │ │ Agents       │  The agents use these to reach the AI. Keys are encrypted and never │
│                  │ │ Banks        │  shown again.                                                       │
│                  │ │ Moodle       │                                                                     │
│                  │ │ Language     │  Anthropic          added 3 Oct · last used today    Test  Replace  ⋯│
│                  │ │ Account      │  xAI                not added                         [ Add a key ] │
│                  │ └──────────────┘  OpenAI-compatible  not added                         [ Add a key ] │
│                  │                                                                                      │
│                  │                   Agents                                                             │
│                  │                   Preset  ( ) Quick  (•) Balanced  ( ) Careful   ( ) Custom         │
│                  │                   Balanced: good questions at a moderate cost. Uses your Anthropic   │
│                  │                   key.                                                               │
│                  │                   ▸ Custom: model and effort per agent                               │
│                  │                     Concierge  [model ▾] [effort ▾]                                  │
│                  │                     Planner    [model ▾] [effort ▾]                                  │
│                  │                     Author     [model ▾] [effort ▾]   [x] Author on                  │
│                  │                     Reference picker [model ▾]                                       │
│                  │                     "recommended: …" under any agent off the recommendation          │
│                  │                     [ Back to recommended ]                                          │
└──────────────────┴──────────────────────────────────────────────────────────────────────────────────────┘
```

Detail per tab in flow 7.

### S14. Usage (full page)

```
┌──────────────────┬──────────────────────────────────────────────────────────────────────────────────────┐
│ …rail…           │ Usage                     [ This month ▾ ]   By: (•) day ( ) question ( ) agent       │
│                  │                                                                                      │
│                  │ BYOK:  Estimated cost this month   $4.10      Your providers bill you; this is our   │
│                  │                                               estimate from their list prices.       │
│                  │ Metered: This month so far        $4.10 of $15.00 included  ·  resets 1 Nov          │
│                  │          ███████████░░░░░░░░░░░░░ 27%      Nothing is charged yet.                   │
│                  │                                                                                      │
│                  │   $ │      ▇                                                                         │
│                  │     │  ▃   █        ▅                stacked by agent: Planner · Author · Concierge  │
│                  │     │  █ ▁ █   ▂    █                (labels on hover and in the table below)        │
│                  │     └──────────────────────────                                                       │
│                  │       1  2  3  …                                                                      │
│                  │ QUESTION                         CONVERSATIONS  BUILDS   ESTIMATED                   │
│                  │ Factorise a monic quadratic      1              2        $0.62                       │
│                  │ U09.08 Bilinearity Orthonormal…  2              3        $1.40                       │
│                  │                                                                                      │
│                  │ Limits   Pause the agents when this month reaches [ $20 ]   Warn me at [ 80% ]       │
└──────────────────┴──────────────────────────────────────────────────────────────────────────────────────┘
```

All amounts are placeholders. Detail in flow 8.

---

## 4. The flows, step by step, with every state

### Flow 1. First visit

1. **Sign in** (S1). Working → Waiting for GitHub. Error → "GitHub didn't answer. Try again in a moment." Done →
   S2. Returning user with everything set → straight to the last conversation.
2. **Connect a bank** (S2 step 2). Empty: the explanation + two buttons. Working: "Finish on GitHub, then come
   back here." then "Looking inside <repo>…". Errors: no write access (read-only offer), unknown contents,
   GitHub unreachable ("We couldn't reach GitHub. Your choice is saved; we'll try again. [Try now]"), App
   uninstalled meanwhile ("[App] no longer has access to this repository on GitHub. [Reconnect]"). Done: bank
   named, layout detected (native or Git-sync), shown in words.
3. **"I don't have a bank yet"** (S2 Create). Working: "Creating your bank…". Error with way out (create it
   yourself on GitHub, then choose it). Done: "Created. It's empty."
4. **AI access** (S2 step 3). BYOK: add key (Checking / Works / Refused / Unreachable / Skip). Metered: one
   sentence and Start. Either way, the other option is one link away.
5. **Landing**: the checklist collapses, the Concierge greeting appears (S3). First-time-only coach marks,
   three at most, each dismissible: the composer ("Tell the agents what you need"), the Bank button ("Browse
   for free; looking never costs anything"), the run pill's place ("When the agents work, Stop is here").

Forgejo later: S1 gains a working "Continue with Forgejo" (asks for the server address first: "Your Forgejo
address, e.g. git.myschool.edu"), and S2 offers "Choose a repository on Forgejo". Nothing else changes,
because the copy never says "GitHub" outside these two buttons and the "For Git users" folds.

### Flow 2. Browse a bank and preview a question

1. Bank in the rail (or `@` / Ctrl+K) → the Shelf on the Table (S5). Loading: "Opening the bank…". Error:
   access lost / unreachable, with Reconnect / Try again. Empty: "No questions yet…".
2. Type to filter ("plane", "U07", a tag, an idnumber).
3. Click a row → Try (S4). The composer shows the context chip. **Nothing else happens.** No model call, no
   branch, no issue, no PR (rule 2026-09-29).
4. Try it as a student: type, see validation, Check answer, see feedback and the mark with "Correct /
   Partially correct / Incorrect" in words beside it (parity E2). Fill in correct answers, Start again.
5. Variants: the Variant dropdown / New variant. A question with no randomisation hides the control.
6. Language: for P2 U07.02, "Italiano / English". The preview language is a separate setting from the
   interface language (flow 7).
7. Versions tab: a list, newest first:
   ```
   Version 3 · latest · in the bank       30 Sep   "Human edit: question text"
   Version 2                              24 Sep   …
   Version 1                              17 Aug   …
   Draft 2 · with the Planner (not in the bank yet)   2 Oct   [Open the conversation]
   ```
   Clicking a version previews it ("Version 2 of 3 · not the latest", amber). Commit subjects are shown as
   history notes; dates and subjects above are placeholders.
8. From here, three exits, none automatic: **Edit** (flow 4), **Ask the agents about this question** (puts the
   context chip and focus in the composer), **Download for Moodle** (flow 5).

States of the Try view are in S4. A slow render (the Parsons question took 1.35 s alone and up to 8.8 s in a
64-request burst, `ground_content.md` 2.4) keeps the previous render visible with a thin progress line at the
top of the question; after 3 s, "Still preparing this question in STACK…".

### Flow 3. Ask the agents for a new question

**3a. The plan conversation (Concierge → Planner)**
1. Empty thread (S3). Type a request; Send. The first message starts the run (the first billed call;
   "Nothing is billed until you send a message").
2. Concierge working: thinking strip "Concierge is thinking"; the composer's Send becomes Stop. Status lines
   for what it does ("Looking through the bank"). It hands over to the Planner with the bank named (the
   Concierge's bank enum means there is no "which bank?" round, CLAUDE.md).
3. Handoff divider. The composer's "To:" chip now says **Planner**.
4. The Planner asks only what is genuinely open (Michele's "reduce confirmation loops"), then presents the
   plan card (S6). Working: thinking strip.
5. **Build this** (or type "go ahead") → the Planner locks the plan.
   - Error: the Planner fails to call its tool and the run stops: error card (flow 9).
   - Changing your mind: "Change something…" or typing a change; a revised plan card replaces the old one
     ("Replaced by the revised plan below").
6. Switch agent: the "To: Planner ▾" chip offers "Talk to the Concierge instead". While a Planner session is
   live, a confirm dialog (the one confirmation in this feature, parity B8): "Leave the Planner? The draft
   for 'Factorise a monic quadratic' stays as it is, and you can come back to it. [Yes, leave] [Stay]".
   While an agent is mid-reply the switch waits: "The Planner is still replying. Switch when it's done, or
   Stop." (parity B7).

**3b. The build** (S7; minute by minute in section 5)
- Working: the build card's checklist; live thinking; elapsed time; Stop everywhere.
- STACK found a problem: the attempt row turns red with the quoted error, and the next attempt starts by
  itself (no confirmation).
- Out of attempts (3 failed): the card ends "STACK still found a problem after 3 attempts. The Planner will
  look at it with you." and the Planner's review follows (a failed-build review offers **Ask for changes** and
  **Leave it for later**; Approve is not offered, `agents/planner.py:568-572`).
- Paused between builds: S9.
- Stopped: "Stopped. Nothing more runs or is billed. Anything already saved stays in this question's draft."
  (parity C10, reworded) + "Start again from here" (starts a new sitting on the same question).
- Error: flow 9.
- Done: the card collapses to "Build 1 · done in 2 attempts · 2 min 12 s · Show steps".

**3c. The review** (S8)
- Working: "Planner is reviewing the draft" (thinking strip).
- Questions to settle: one row per qtest observation, as a plain sentence and two choices. Unanswered → the
  decision buttons say "Answer the question above first" (for Approve and Ask for changes), while Leave it for
  later and Discard stay available (verdicts are "optional for PAUSE/ABANDON", `agents/planner.py:864-866`).
- Decide → visible message in your words → the Planner's recorded decision → receipt card.
- Ask for changes → Build 2 card (with the draft as starting point) → Review 2.
- Approve → "Put in the bank as version 1" + Download for Moodle.
- Error during merge: "We couldn't put it in the bank: «reason in words». Your draft is safe. [Try again]".
- The conversation's state chip in the rail follows: Planning → Building → Waiting for you → In the bank.

### Flow 4. Edit by hand

1. Open Edit from any question card or the Table's tab (S10). Any question you can see can be edited (parity
   D13, Michele 2026-09-29), including a bank version nobody is working on.
2. Sections collapsed; open what you need. Each change shows "Your unsaved edit" in the header badge.
3. Live validation in the bottom bar; live preview in Try (side by side on wide screens: the Table splits
   Edit | Try at ≥ 1680 px; below that, Try is a tab and a small "preview" thumbnail sits in the bottom bar).
4. Undo / Redo / Back to the last save, per section and for everything.
5. States:
   - Empty question (a brand-new one with no content): "This question is empty. Start with the question
     text, or ask the agents to write a first draft."
   - Read-only while the Author builds: all fields disabled with the reason; the bar shows "Unlocks when the
     build finishes" (parity D3).
   - A newer draft arrives while you have unsaved edits: an amber line "A newer draft (Draft 3) is on the
     table; you're editing Draft 2. Your edits stay until you load it. [Load Draft 3]" (parity D2).
   - A section that can't be shown as a form: "This response tree is written in a way the form can't show
     safely, so here it is as text." (parity D6 fallback).
   - Doesn't build: red bar with STACK's message and "Go to the problem" (jumps to and opens the section).
   - Checker down: "We can't check with STACK right now. You can keep editing and save; we'll check when it's
     back." (Save stays allowed: the bank write path enforces import-safety itself, CLAUDE.md.)
6. Save (flow 5). In a conversation with the Planner, saving leaves a **your-edit card** in the thread ("You
   edited by hand: response tree prt_ans1. Saved as Draft 3. The Planner will see this with your next
   message.") with a quick action **Tell the Planner now** that focuses the composer with "I edited it by
   hand: " (replaces the dev UI's separate "Save & tell Planner"; one save verb instead of four).

### Flow 5. Save, put in the bank, export

**What "save" means, in teacher words.** There are exactly two verbs:
- **Save draft**: keep my changes. Every save is kept; the bank's copy doesn't change. (Under the hood: a
  commit on the question's draft branch; the first save on a question opens a pull request, parity D13.)
- **Put in the bank**: make this draft the version everyone gets. (Under the hood: merge.) Offered on a draft's
  card and in the Table header as "Put in the bank…" with a confirm sheet: "Put Draft 3 in the bank as
  version 6? Version 5 stays in the history."

Steps and states for Save draft:
1. Click Save draft. Nothing changed → "Nothing to save: this is the same as the last save." (parity D13).
2. First save on this question → the explanation sheet (S11), once per user ("Don't explain again").
3. Where it goes:
   - One draft already open → it goes there, said in the receipt.
   - Several drafts open → "This question already has 2 drafts in progress. Save into which? (•) Draft with
     the Planner, 2 Oct  ( ) Your draft, 28 Sep  ( ) Start a separate draft" (parity `save_needs_a_choice`,
     `agents/app_service.py:598-605`). The choice appears immediately (today's bug, TODO.md:25, shows it a
     click late).
   - The draft has moved on since you opened it → "The draft changed since you opened it (the Author saved
     Draft 3). Save yours on top, replacing those changes, or load Draft 3 first? [Load Draft 3] [Save mine
     anyway]".
4. Saving: "Saving…" on the button (git push can take a few seconds).
5. Done: receipt "Saved as Draft 3 · 14:02" in the Table header and (if in a conversation) the your-edit card.
6. Errors:
   - No permission: "You can read this bank but not change it. Ask its owner for write access, or download your
     version so nothing is lost. [Download for Moodle] [Copy the changes as text]".
   - Push rejected because the bank moved: "Someone else changed this draft at the same time. [Get their
     changes and try again]".
   - Bank unreachable: "We couldn't reach GitHub. Your edit is still here, unsaved. [Try again]".
   - Allowed only at the right moments: while an agent is mid-step the button reads "Save when the Planner
     is done" (parity `save_blocked`, `agents/app_service.py:536-562`).
7. Gitsync bank: "Put in the bank" adds the note "Moodle picks this up the next time Git sync runs."

Export: S11, from a question card, the Table's ⋯, or after Approve. Download is a browser download (not a file
on our server: parity finding 8). The import-page link is the user's own, from Settings. **No call to Moodle.**

### Flow 6. The uploads library

1. **Add**: Library → Add files / drag-and-drop; or the composer's "+ file" (uploads into the Library and
   attaches a chip to the message); or drop a file onto the thread.
2. **States per file**:
   - Uploading: "Uploading… 3.1 of 4.8 MB" with Cancel.
   - Reading: "Reading… 60%" (pages for a PDF: "page 9 of 14"). The thread can be used meanwhile; a file chip
     in the composer shows "Still reading; you can send now and the agents will wait for it" (ESTIMATE of the
     right behaviour; D9 not designed in code).
   - Ready: "Ready · 14 pages".
   - No text: "We couldn't find any text in this PDF; it may be scanned pages. Upload a text version, or the
     LaTeX source if you have it." [Remove]. (Text recognition on scans: not decided.)
   - Too big / wrong type: "Files up to 25 MB, as PDF, .tex, .md or .txt." (limits are placeholders).
   - Failed: "Reading this file failed on our side. [Try again] [Remove]".
3. **Use as context**: in the composer, "Make a question from exercise 3 of @Cap9_metodi.pdf". The Planner's
   reply carries a file chip "Read: Cap9_metodi.pdf, pages 3-4"; clicking it opens the file at those pages in
   the Table (a fourth Table mode, read-only). The plan card's "Reference" row lists the passages the Author
   will be given. Inside the build card: "Author was given: Cap9_metodi.pdf, pages 3-4".
4. **Which agent saw which file**: the file's "Used by" list in the Library (agent, conversation, date, pages
   or passages), and the chips in each thread. Hidden agents are named here (the reference picker is shown as
   "Reference picker") because this is an audit view.
5. **Delete**: ⋯ → Delete → "Delete Cap9_metodi.pdf? The agents won't be offered it again. Conversations
   that already quoted it keep those quotes." [Delete] [Cancel]. Done: "Deleted."
6. **Privacy line** on the Library page: "Your files are used only in your conversations. They are never
   shared with other users." (true only if the D9 build makes it so; see Flags).
7. **Safety** (visible to the user only when it triggers): an agent action that would change the bank on
   the strength of a file's text (delete, push to the bank's main copy) always needs your click on a card
   ("The Concierge wants to delete U3.08 from the bank. [Delete it] [Don't]"). See Flags (prompt injection).

### Flow 7. Settings

- **AI keys** (BYOK; also visible in metered mode as "Use my own key instead"):
  - Add: provider, key, "Check and save". Same states as S2.
  - Test: "Works (checked just now)" / "Refused: …" / "Out of credit at xAI: top up on xAI's site." / "Couldn't
    reach xAI".
  - Replace: "Paste the new key. The old one is deleted as soon as the new one works."
  - Delete: "Delete your Anthropic key? Agents set to Anthropic models will stop working until you add a key
    or pick other models. [Delete key]". If a run is in progress: "A build is using this key right now. Delete
    after it finishes, or Stop it first."
  - **Never shown again**: after saving, the row shows provider, "added 3 Oct", "last used today". No field
    ever re-displays the key; the server never returns it (D8). Whether to show a fingerprint ("ends in 7Qx")
    is a decision for Michele (Flags).
  - OpenAI-compatible: label, service address (https only), key, model name; "Check" makes one tiny request.
- **Agents**: presets **Quick / Balanced / Careful** (names and contents to settle), each a model + effort per
  agent, chosen **among the providers you have keys for** (model-agnostic: a preset is a recipe, not a
  vendor). "Custom" reveals the per-agent table: model (readable names), effort (that model's own levels, or
  "This model has no effort setting"), the recommended note, "Author on" toggle, "Back to recommended" (parity
  F2-F5). A model with no key shows "Needs an xAI key · Add" inline (parity F3, reworded from ".env").
  Provider-specific extras (Anthropic's cache freshness, parity F1) live under "Advanced", per provider.
  Changes apply from the agent's next turn, also mid-run; the thread gets a status line "Author now on
  Careful" (logged into *this* session, fixing parity finding 3).
- **Banks**: list, add (GitHub App flow), rename, set **default bank**, remove from [App] ("This only
  disconnects it here; the repository and its questions stay on GitHub.").
- **Moodle**: "Your Moodle import page" (URL, with "How do I find it? In Moodle, open your course's question
  bank and choose Import; copy that page's address."). Several courses: a list with names.
- **Language**: Interface language (English first; others later). "Preview questions in" (the language a
  multilingual question opens in). Kept separate (`ground_content.md` 2.7).
- **Account**: GitHub identity, sign out, delete account and data.
- **Defaults for new questions** (inside Agents or its own small section): Penalty 0 (house rule; changing it
  shows "Your house rule is 0. Change anyway?"), follow-through scores full marks (house rule), languages.

Every setting saves on change with a quiet "Saved" tick; no Save button on this page.

### Flow 8. Usage

1. Usage in the rail → S14. Default: this month, by day.
2. By day: stacked bars by agent (Planner, Author, Concierge, Reference picker); table below with exact
   figures (the chart is never the only carrier of a number).
3. By question: one row per question, with conversations, builds, estimated cost; click → the conversations.
4. By agent: which agent spends what, with the model used.
5. **BYOK**: every figure says "estimated". Footnote: "From the provider's list prices on the day; your
   provider's invoice is the real figure. Calls you make with this key elsewhere are not counted here."
6. **Metered**: "This month so far $X of $Y included · resets 1 Nov · Nothing is charged yet." (payments off).
7. **Limits**: "Pause the agents when this month reaches [$ ]" and "Warn me at [80%]". When reached mid-run,
   the run stops at the next step boundary (the Stop hook point, `backend.py:869` per
   `ground_single_user.md` A9): error-style card "You've reached the limit you set ($20 this month). The agents
   stopped before the next step; your draft is safe. [Raise the limit] [Leave it]".
8. States: empty ("No usage yet. It appears here after your first conversation."), loading (skeleton bars),
   error ("We couldn't load your usage. [Try again]"). Usage is never shown in the thread during a run (rule);
   after a run, the end card has a quiet "See usage" link and no number.

### Flow 9. Errors and edge states

Every error card has: what happened (one sentence), what is safe ("your draft is safe"), one primary way out,
and "Technical details" folded. Wording reuses `describe_crash` (`ui/run_status.py:134-184`) minus every
".env" and "restart the app".

| Situation | Where it shows | Copy | Way out |
|---|---|---|---|
| **Key refused** (BYOK) | Error card in thread; run pill red | "Anthropic refused your key: it may be mistyped, expired or revoked. Nothing was lost." | [Replace the key] → after replacing, [Carry on] restarts from the last saved point |
| **Out of credit** (BYOK) | Error card | "The account behind your xAI key is out of credit. Top it up on xAI's site, or switch the agents to another provider for now." | [Switch models] [Open xAI ↗] |
| **Allowance used** (metered) | Error card | "You've used this month's included AI. It resets on 1 Nov." | [See usage]; [Use my own key] |
| **Model not allowed** | Error card | "This key isn't allowed to use Claude Opus. Pick another model for the Author." | [Change models] |
| **Provider busy / down** | Inline in the build card first ("The AI service is busy, so the agents are waiting a moment and trying again", `ui/run_status.py:81-82`), error card if it persists | "The AI service is having problems right now and still was after several tries." | [Try again] |
| **STACK checker down** | Build card step + Table banner | "Our STACK checker isn't answering. Your draft is safe; the build is waiting and will retry." After retries: "…so the build stopped. [Try again]" | [Try again]; editing still works |
| **Bank push failed / no permission** | Error card or Save sheet | "We couldn't save to 'Linear algebra - Trieste': your GitHub account can read this bank but not change it." | [Download your version] [Ask the owner (copy a message)] |
| **Bank moved under us** | Save sheet | "Someone else changed this draft at the same time." | [Get their changes and try again] |
| **Run crashed** | Error card | "Something went wrong inside the agents and the run stopped. Everything saved before this is safe." | [Start again from here] + Technical details |
| **Reply cut off / empty reply** | Error card | "An agent's reply was cut off before it finished. Starting again usually works." | [Start again from here] |
| **Network lost mid-run** | Top banner, thread dims slightly | "You're offline. The agents keep working on our server; this page catches up when you're back." Stop shows "Stop needs a connection". Typed text stays in the composer. | Automatic reconnect; [Try now] |
| **Page refreshed mid-run** | The thread reloads, the build card picks up live | toast: "Back in. The build carried on while you were away." | none needed |
| **Server restarted mid-run** | Error card | "Our server restarted while the Author was working. Your draft up to the last check is safe." | [Pick up where we left off] (resumes the question, not the thread: `ground_single_user.md`:115) |
| **Two tabs, same conversation** | Both tabs live; composer works in either | In the second tab, the editor shows "This question is open for editing in another tab. [Edit here instead]" | Taking over makes the other tab read-only with the same message |
| **Two tabs, different conversations, same question** | Editor + Save | Save's "draft changed" path above | as above |
| **Session expired** | Modal | "You've been signed out. Sign in again to carry on; your conversation is kept." | [Continue with GitHub] |
| **GitHub App uninstalled** | Shelf / Save | "[App] no longer has access to this repository on GitHub." | [Reconnect on GitHub] |

---

## 5. A typical build, minute by minute

Scenario: S6 → S8, the factorising question. Timings are an **ESTIMATE** built from measured figures: a model
call's wall-clock is median 13.4 s, p90 43.9 s (`ground_single_user.md`:110, 539 real calls), a STACK `/test`
of P1 takes 188 ms (`ground_content.md` 2.4). The Author's draft call is the long one.

| Clock | What runs (code) | What the user sees |
|---|---|---|
| 0:00 | User clicks **Build this**; message sent; Planner `finalize_plan` | Your bubble "Looks good, build it." Thinking strip under Planner. Run pill appears top right: "Planner is locking in the plan  [Stop]". Composer: Send → Stop. |
| 0:08 | Planner reply; `round_start` (build 1) | "Locked in. Building now." The **build card** appears and pins above the composer: "BUILD 1 · 0:00". |
| 0:08-0:20 | Retriever `selecting` → `selected` | Row "Picking reference notes for the Author" with a spinner → "✓ Picked 3 reference notes · Show" (names on expand). Retriever is never named. |
| 0:20-1:15 | Author `proposing` (one long call with thinking) | Row "Attempt 1 · Author is writing the draft" + **live thinking box** (last ~6 lines, smooth scroll, full text on Expand). Pill: "Author is writing the draft (attempt 1 of 3)". |
| 1:15 | `applying_edits`, `assembling`, `stack_api checking` (< 1 s) | Rows flip quickly: "Putting the draft together" → "Checking with STACK". No flashing: rows shorter than 400 ms are shown as already done. |
| 1:16 | `check_failed` | "✕ STACK found a problem", the error quoted exactly. The next row starts by itself: "Attempt 2 of 3 · Author is fixing it". |
| 1:16-1:55 | Author attempt 2 (shorter: it fixes one thing) | Live thinking again. Elapsed 1:47 in the card header. |
| 1:56 | `check_passed` (3 tests run, 1 observation) | "✓ Passed STACK's checks (3 tests)". A **question card "Draft 1"** appears inside the build card with [Try it]. If the Table is open, it cross-fades to Draft 1 in Try. The editor stays read-only until the review hands the turn to the user. |
| 1:56-2:20 | Planner reviews (reads the build result with the draft and the observation) | Row "Planner is reviewing the draft"; thinking strip. |
| 2:20 | Planner review message (waiting for the user) | The build card collapses to one line "Build 1 · done in 2 attempts · 2 min 12 s". The **review card** appears (S8). The pill disappears (nobody is working). The composer returns, "To: Planner". Editor unlocks. The rail chip becomes "Waiting for you". |
| ~2:40 | User answers test 3 "No, fix it", clicks **Ask for changes**, sends | Your bubble with the feedback. The Planner records REJECT, keeping the draft. |
| 2:45 | (only if a setting changed for the round) `build_round_pause` | The **pause card** with Continue (S9). Otherwise build 2 starts at once. |
| 2:45-4:00 | Build 2: Author revises from Draft 1 → STACK passes → Planner reviews | Build 2 card, same pattern, usually one attempt. Review 2 with no open questions: **Approve and put in the bank** primary. |
| ~4:10 | User approves; Planner `submit_review_decision` APPROVE; merge | Receipt card "Put in the bank as version 1" with [Download for Moodle]. End card when the sitting ends. |

**Stop at any moment.** Pressing Stop (any of its three places, or Ctrl+.) changes every Stop to "Stopping…"
and the current row to "Stopping after this step" when the step is a STACK check or a git save, which finish
first (`agents/app_service.py:210`); a model call stops at its next streamed event. Then the build card ends
"Stopped by you at 1:32" and the stopped card says what is safe. Stop never asks "are you sure?".

**Thinking, seen and unseen.** Live thinking shows in exactly one place, the current row of the build card (or
the strip under the agent who is replying). Finished thinking folds to "Thought for 52 s · Show", which
opens the full text (the dev UI cuts saved thinking at 800 characters, `ui/chat_panel.py:25`; here the fold
removes the need to cut, and the full text is capped only for memory, as the live view is at 20,000
characters, `ui/chat_panel.py:120-170`).

---

## 6. Key components (design-system seed) and visual tone

### Components

Frame and navigation
1. **App frame**: rail + top bar + Thread + optional Table; draggable divider; tablet sheet behaviour.
2. **Rail item / Conversation row**: title (question name), state chip, unread dot when an agent finished
   while you were elsewhere.
3. **Bank switcher**: bank name + layout note; "Manage banks".
4. **Run pill**: agent avatar, plain activity line, round/attempt, Stop; states idle (hidden), working,
   stopping, waiting-for-you (amber dot, "Waiting for you"), error (red, "Stopped: see the conversation").
5. **Finder (Ctrl+K)**: questions, files, conversations, settings.

Thread
6. **Message** (agent / you), with avatar, name, time; supports maths (MathJax) and file chips.
7. **Thinking strip** (live / folded / expanded), with a reduced-motion variant.
8. **Handoff divider**.
9. **Status line**.
10. **Composer**: To-chip (agent switch), context chip(s) (question, version, files), text area, @ and + file,
    Send/Stop toggle, Continue bar variant, locked variant with reason.
11. **Card shell** (header, body, action row, quiet state, pinned state) and its kinds: **Question card**,
    **Plan card** (section rows with Fixed / Open tags), **Build card** (step list: done / current / pending /
    failed; attempt groups; live thinking box; error quote), **Pause card**, **Review card** (checked list,
    deviations, observation rows with a two-choice control, decision bar with conditional primary),
    **Your-edit card** (changed sections, Show changes diff), **Receipt card**, **Error card** (message, what's
    safe, one way out, Technical details), **End card**, **Setup checklist card**.
12. **Outline popover** (jump to cards).

Table
13. **Table header**: title, version badge, idnumber chip, tags, tabs, close, ⋯ menu.
14. **Version badge**: in-the-bank-latest / older / draft / unsaved edit (colour + words + icon).
15. **Interactive question frame**: STACK render in a sandboxed frame, Check answer, Fill in correct answers,
    Start again, verdict label, loading cross-fade, error states.
16. **Variant picker** and **Language picker**.
17. **Technical information** fold.
18. **Shelf list row** and filters.
19. **Versions list row**.
20. **Editor section** (collapsible, summary line, per-section ⋯: undo, back to last save, show as text).
21. **Code field** (highlighting for CASText, LaTeX, `{@ @}`, HTML).
22. **Keyed form** (fixed label, dropdown with Moodle values, default-as-help, add line).
23. **PRT editor**: PRT settings row, **node row** (collapsed/expanded), **branch row** (Mod, Score, Penalty,
    Next, Answer note, Feedback), Add node, Delete node, Delete tree.
24. **PRT tree graph** (SVG; nodes numbered from 1; T/F labelled edges; end scores; click-to-select; keyboard
    traversable; reachability warning).
25. **Question tests panel** (collapsed by default; one tab or row per test; inputs and expected outcome).
26. **Editor status bar** (builds / doesn't build / checking / checker down; Check with STACK; Save draft).

Pages and dialogs
27. **Sheet** (Save, Export, Put in the bank, confirm dialogs) with a single primary.
28. **Settings row** (label, help, control, saved tick), **Key row**, **Preset picker**.
29. **Usage chart** (stacked bars) + **usage table**, **limit fields**, **allowance meter**.
30. **File row** with status (uploading / reading / ready / no text / failed), **Used-by list**, **drop zone**.
31. **Banner** (offline, reconnecting), **Toast** (back in, saved).
32. **Empty state** block (one sentence + one action).

### Visual tone

- **Mood**: a calm, well-made writing tool with a mathematician's precision: professional but warm, never
  playful about the maths, a little warmth in the wording and the agents' avatars.
- **Colour**: warm paper background (light: near-white with a hint of warmth; dark: deep ink-blue grey),
  ink text, **one accent** (deep teal) for primary actions and links. **Agent identity** by a small coloured
  ring on a line icon, always with the name: Concierge (compass, amber), Planner (map, indigo), Author (pen,
  teal-green), STACK checker (check-square, slate). Status colours are reserved: green = passed / in the bank,
  amber = attention / older version / waiting for you, red = failed / error, violet = your unsaved edit, blue
  = draft. Every status colour is paired with a word and an icon. All tokens defined for light and dark.
- **Type**: a humanist sans for UI and messages (Inter or Source Sans 3), 16 px body in the thread at 1.55
  line height; a monospace for code fields (JetBrains Mono or Source Code Pro), 13.5-14 px; maths in MathJax
  at the text size. Headings sparse; each card has a small uppercase eyebrow for its kind (PLAN, BUILD 1,
  REVIEW) and a sentence-case title; nothing else is set in capitals.
- **Density**: the Thread is airy (one idea per card, generous spacing, max line length ~72 characters); the
  Table's editor is compact (14 px, tighter rows) because experts work there. The two densities side by side
  are deliberate: reading on the left, working on the right.
- **Motion**: only to explain change: cards appear with a short rise, the build card's rows tick over, the
  Table cross-fades between renders. No spinners longer than a step; long waits show live thinking instead.
  All motion respects `prefers-reduced-motion`.

---

## 7. Accessibility (WCAG 2.1 AA)

Keyboard
- Every action is reachable by Tab in visual order: rail → top bar (bank, run pill Stop) → thread → composer
  → Table. Skip links: "Skip to the conversation", "Skip to the composer", "Skip to the question".
- Stop: a real button in the top bar's tab order whenever a run is active, plus Ctrl+. (and Cmd+.). Esc never
  stops.
- Cards are `article` landmarks with headings ("Build 1", "Review of Draft 1"); `h` / Shift+`h` style heading
  navigation works for screen-reader users; the Outline popover gives the same for sighted keyboard users.
- The PRT tree graph is an interactive `tree` (`role="tree"`, nodes as `treeitem` with labels like "Node 3,
  orthogonal equals true. True: score 0.5, stop. False: go to node 4."); arrow keys move along T/F branches;
  Enter opens the node row. The node rows are the primary, fully equivalent representation; the graph is an
  aid, never the only way to see routing.
- Composer: Enter inserts a newline, Ctrl+Enter sends (avoids accidental billed sends); configurable.

Focus
- Visible focus ring (2 px accent + 2 px offset, ≥ 3:1 against both backgrounds).
- When a card asks for something (review, pause), focus is **not stolen**; a polite announcement says "The
  Planner's review is ready", and the card's first control is one Tab away via "Jump to what needs you"
  (Alt+J).
- Sheets and dialogs trap focus and return it to the opener; the Table's opening moves focus to its heading
  only when the user opened it, never when an agent did.

Live regions (streaming text)
- **Agent messages**: rendered when complete (not token-streamed into the accessibility tree); the message
  container is `aria-live="polite"` and announces "Planner replied" plus the first sentence.
- **Thinking**: `aria-live="off"`. Screen readers get "Author is thinking" once at start and "Author finished
  thinking, 52 seconds" at the end; the full text is available on demand.
- **Build progress**: a single visually hidden `status` region announces step changes, throttled to one per
  5 s, skipping rows under 1 s ("Checking with STACK. STACK found a problem. Attempt 2 of 3 started.").
- **Errors**: `role="alert"` (assertive) once; the card itself stays reachable.
- **Validation in Try**: STACK's validation area gets `aria-live="polite"` with a 1 s debounce matching the
  API's.

Contrast and colour
- Text ≥ 4.5:1, large text and UI components ≥ 3:1, in light and dark. The T/F edge colours are paired with
  "T"/"F" labels; status badges always carry words; the chart's agent colours are backed by the table.

Other
- Maths: MathJax output with its accessibility extension (speech text) enabled; LaTeX source available.
- STACK widgets (matrix, Parsons, JSXGraph) are STACK's own; their accessibility is STACK's (UNVERIFIED how
  good it is; Parsons drag-and-drop has a double-click alternative in P6's own instructions).
- Zoom to 200% and 320 px reflow for the Thread; the editor is exempt only below tablet width, with a
  stated alternative (Try).
- Time limits: none. Session expiry keeps the thread and the composer draft.

---

## 8. What this concept is deliberately bad at

1. **Working without the agents.** A teacher who only wants to browse, fix a typo and export still lives in a
   conversation-shaped app: the Table is a side panel, and the empty Thread beside it is dead space. It is
   usable (everything works without sending a message), but it never feels like a bank manager.
2. **Bulk and overview work.** Reviewing 40 questions, retagging a unit, exporting a whole category, comparing
   two versions side by side, seeing at a glance which questions lack idnumbers: none of these has a home.
   The Shelf is a list, not a workspace. (The Concierge can do bulk jobs in words, which is slower and costs
   money.)
3. **Fast expert editing.** The editor is one tab in a panel at ~640 px. An expert who wants the whole form, the
   tree and the preview at full width gets it only on a very wide screen (≥ 1680 px split) or by closing the
   thread to widen the Table.
4. **Long threads.** After three builds and two reviews, the thread is long, and the useful thing (the latest
   draft) is at the bottom of a lot of history. Quiet older cards and the Outline help, but the conversation
   metaphor makes history the default view.
5. **Tablet.** Thread and Table cannot be read together at 800 px; the sheet hides the conversation while you
   look at the question.
6. **Determinism.** Review decisions go through the Planner as words (by design today). A button that reads
   "Approve" still depends on a model recording APPROVE; it adds a call, some seconds and a small chance of
   misreading (Flags).
7. **Cost anxiety.** A chat box invites typing, and typing is the billed act. The "Nothing is billed until you
   send" line and free browsing reduce, but don't remove, the feeling that every sentence costs money,
   especially with no running cost shown.
8. **Several questions at once.** One conversation per question is natural; the Concierge doing work across
   several questions in one sitting makes the rail's "named after the question" rule fuzzy.
9. **Discoverability of power.** Variants, technical information, per-agent models, test editing are all one
   step away by design; a power user has to learn where.

---

## 9. Flags (problems with decided items, risks, things not verified)

1. **The "pause between build rounds" does not happen between ordinary rounds today.** `build_round_pause` is
   emitted only when an agent setting was just changed (`agents/planned_authoring.py:615-686`, "on the ordinary
   path… this now does nothing at all"). The concept shows Continue wherever the run emits it. A "pause before
   every build" option would be new behaviour and a product decision for Michele.
2. **Review and plan buttons become words for a model.** To keep "a decision exists only through
   submit_review_decision" (`agents/planner.py:590-592`), the buttons send plain messages. That costs a model
   call and can be misread. A deterministic structured channel would be better, but the reply channel today
   is shared with navigation markers and spoofable (parity finding 5, `agents/navigation_request.py:79,110-116`);
   any structured decision must use a separate, server-validated API, never a marker in the text.
3. **"Put in the bank" outside an agent run has no service call.** Merging today is a Planner approval or the
   Concierge's `merge_branch_to_main`, gated only by the prompt (`ground_single_user.md` B8,
   `agents/question_bank.py:2157-2361`). The concept's interface-issued "Put in the bank…" button needs a new,
   code-gated service operation. The same gate is needed for agent-initiated deletes/pushes (uploads make
   prompt injection a real path, B8).
4. **Showing a key fingerprint ("ends in 7Qx") vs D8.** D8 says keys are never sent back to the browser. The
   concept shows only provider, date added and last used. A last-4 fingerprint (stored at entry, not
   decrypted) is a common convenience; it is a decision for Michele, not assumed here.
5. **"Create a bank for me" is UNVERIFIED** with a GitHub App: whether an App's user token can create a
   repository in a personal account (vs an organisation) was not checked. The design has a fallback (create
   on GitHub, then choose it).
6. **Two tabs.** Today each tab is its own session (`ui/tab_state.py:12-36`); the concept assumes D11's
   per-user run registry so two tabs mirror one conversation, plus a new editor soft lock. Neither exists. The
   existing worktree-prune race with two sittings on one bank (`ground_single_user.md` B6) must be fixed before
   this is safe.
7. **Model-agnostic risks**: (a) presets must be recipes resolved against the providers the user has keys for,
   never "the Anthropic preset"; (b) BYOK is Anthropic-only below the service today (parity finding 6,
   `agents/backend_router.py:75-84`), so building the key screen first for Anthropic only would weaken
   model-agnosticism; (c) "OpenAI-compatible with a service address" lets users point our server at any URL
   (SSRF, `ground_single_user.md` A6); (d) Anthropic's cache-freshness control is shown only under that
   provider's Advanced settings.
8. **Repo-agnostic risks**: the copy says "GitHub" only on the sign-in/connect buttons and in "For Git users"
   folds; the "Open it on GitHub" link must come from the repo-host interface ("Open on Forgejo" too). All
   git/gh work today runs as the server's OS user and through the `gh` CLI (`ground_single_user.md` B1-B2);
   the concept's Save/Put-in-the-bank flows need the D7 repo-host interface with per-user tokens.
9. **Preview language**: the STACK-API picks its language from `Accept-Language` and only knows en/de
   (`ground_content.md` 2.7); the concept's separate "Preview questions in" setting depends on the proxy
   pinning that header (D10).
10. **Uploads (D9) are entirely unbuilt**: file events, "used by" tracking, page-level citations and "the agents
    wait for a file still being read" are proposals. The privacy line ("never shared with other users") is a
    requirement for the build, not a fact.
11. **Usage**: per-user metering needs durable per-user usage rows; today usage goes to a shared CSV that
    swallows write errors (`ground_single_user.md` A8, C1). The "Pause the agents at $X" limit needs a check
    at the same hook as Stop. Showing no cost during a run follows the current rule; the limit-reached card is
    not a running cost display, but Michele may want to confirm that reading.
12. **Timings in section 5 are ESTIMATES** from the median/p90 model-call times and one measured `/test`; a
    real build can take far longer (max model call 310 s, `ground_single_user.md`:110). The build card is
    designed so a long wait shows live thinking, not a frozen spinner.
13. **Sample content caveats**: the reference copies may be older than the bank versions (`ground_content.md`
    1.1); they carry penalty 0.1 and follow-through 0.5 in places, which this concept does not show (house rules
    are 0 and 1). The review's "test 3" observation is illustrative; the AlgEquiv fact behind it is standard
    STACK behaviour. The P1 variant numbers were worked out by hand, seed unknown. STACK's validation wording
    in S4 is UNVERIFIED (it is whatever the API returns).
14. **Copy carried over that must change**: the Concierge's intro says "Type 'stop' to abandon this session
    entirely" (`agents/concierge_session.py:121-124`); crash texts say "edit .env and restart"
    (`ui/run_status.py:144-150`); the glossary says "a question bank: a GitHub repository" (parity A2).
15. **Editor on the server vs ported**: the concept's editor (undo, sections, PRT model) needs either a server
    editor model or a TypeScript port of `ui/prt_editor.py` / `ui/keyed_section_editor.py` logic; porting risks
    drift from the parser the Author uses (parity section 3, item 17). Not a UI decision, but it decides how
    "live" the editor's validation can be.
