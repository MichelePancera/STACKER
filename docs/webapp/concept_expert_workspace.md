# Concept: "Workbench", an expert workspace for STACK authors

One UI concept for the paid web app, pushed from one angle: **a dense, fast, keyboard-driven workspace for people
who write STACK questions every day** (Michele editing the Trieste bank in Moodle is the reference user), that a
newcomer can still use on their first visit.

Written 2026-10-03. Read-only grounding: `ground_parity.md` (what the dev UI does), `ground_content.md` (sample
questions, STACK-API surface), `ui/prt_editor.py`, `ui/run_status.py`, `agents/planner.py`,
`agents/planned_authoring.py`, `agents/agent_settings.py`, `agents/model_registry.py`. Nothing was run, nothing in the
repo changed.

How to read it:
- Maths, question names, PRT structures and qtest descriptions are **quoted from `reference/examples/`** (via
  `ground_content.md` §1.5). Penalty is shown as 0 and follow-through as full marks (1), per the house rules, even where
  the reference copy says 0.1 / 0.5 (`ground_content.md` §1.4).
- Bank names ("Linear algebra (Trieste)", "Ghana Additional Maths") are **example labels**, not configured names.
- Timings in §6 are **illustrative, UNVERIFIED** (no run was timed for this).
- Anything the service cannot do today is marked **NEEDS SERVICE** with the gap; §10 collects them.

---

## 1. The concept in one paragraph

Workbench treats a question bank the way a code editor treats a project: **the bank is on the left, open questions
are tabs in the middle, the agents sit in a dock on the right, and checks, tests, versions and the run log live in a
panel at the bottom.** Any question can be open in several views at once (Fields, Preview, PRT tree, Source, Compare),
split side by side, so an author sees the PRT node they are editing, the tree it sits in and the student's view of
the feedback in one glance. Everything has a keyboard path and a command palette (Ctrl K) reaches every action by
name, including "Set the Author's effort to high" or "Compare with version 3". Agents are not a separate mode: a
build runs in the dock while the author keeps browsing other questions, and its draft opens as a read-only tab that
fills in as the Author writes. For a newcomer the same screen starts almost empty: a Start tab with three plain
choices, the agent dock, and nothing else; panes appear when they are first needed, each labelled in words, never
only an icon. **Simple by default, capable on demand**: one obvious primary action per view (top right of the
active pane, filled accent button), everything else quiet.

### Core metaphor and navigation model

**Metaphor: the workbench.** The bank is the drawer of parts, each open question is a piece on the bench, the agents
are an assistant at your elbow, and the bottom panel is the measuring kit (checks, tests, history).

**Always on screen (desktop):**

| Zone | What it holds | Why always there |
|---|---|---|
| **Top bar** | Bank switcher · command field "Search or do something… Ctrl K" · **run pill** with **Stop** · Help (?) · account | Stop must be reachable from anywhere (today it is not: `ui/chat_panel.py:457-468`, parity finding 2). |
| **Activity rail** (48 px, left) | Questions · Uploads · Versions · Usage · Settings, each with a text label on hover and in "Show labels" mode (on for newcomers) | One click or Alt+1..5 to any area. |
| **Status bar** (24 px, bottom) | Bank state ("Up to date · fetched 2 min ago" / "Offline") · STACK checker state ("STACK ✓" / "STACK checker unreachable") · model access ("Your keys: xAI, Anthropic" / "Included plan") · editing state ("2 unsaved changes") · "Looking at: U07.02 v5" (what the agents will hear with your next message) | Health is visible before it bites; nothing hidden behind a gear. No cost here (standing rule: no running cost during a run). |

**How you move:**
- **Ctrl K** command palette: every action by name, with its shortcut shown (§4 S13).
- **Ctrl P** quick-open a question by name, idnumber or tag across all connected banks.
- **Tabs** for open questions; **Ctrl \\** splits the editor area; each pane picks a view: Fields · Preview · Tree ·
  Source · Compare.
- **Layouts** (Alt+Shift+1..4) rearrange panes in one keystroke: **Write** (Preview + Agents), **Edit** (Fields |
  Preview, Tree below), **Review** (Draft preview | Compare with last version, review card in the dock),
  **Library** (explorer wide, table view of the bank). Layouts are saved per user (D11).
- **The agent dock** (Ctrl J toggles) is one conversation per sitting; it follows you across tabs.
- **The bottom panel** (Ctrl \`) tabs: Checks · Question tests · Run log · Problems.

### The newcomer path through the same screen

First contact shows: top bar, rail with labels, the **Start tab**, and the agent dock. No bottom panel, no splits,
no tree. Each extra pane is introduced once, in place, by a one-line hint ("This is the PRT tree: each box is one
check of the student's answer. Close"). A "Show me everything" toggle in Settings › Workspace turns on the expert
layout immediately; a returning expert never sees hints again (stored per user, D11).

---

## 2. Words used on screen

The glossary (Help › "Words used here", also on hover over any underlined term) replaces today's GitHub-specific one
(`ui/app.py:301-322`, parity A2). Technical names are shown only when Settings › Workspace › **"Show technical
names"** is on (default off; experts turn it on and then see branch names, commit ids and PR links as small grey
monospace beside the plain words).

| On screen | Means | Technical name (only with "Show technical names") |
|---|---|---|
| **Bank** | "A shared collection of questions that keeps every version. It lives in a repository on GitHub (or Forgejo), so your colleagues can use it too." | git repository |
| **Version** | "A saved state of a question. The bank keeps all of them; you can look at or go back to any." | commit |
| **Draft** | "Versions you've saved that aren't in the bank's main collection yet. Colleagues see the published version until you publish." | branch + pull request |
| **Publish** | "Put this draft into the bank's main collection." | merge to `main` |
| **Answer check** (in prose) / **PRT** (as the section title, since Moodle uses it) | "How a student's answer is marked: a small tree of checks, each one true or false, each ending in a score and feedback." | potential response tree |
| **Question test** | "A saved example answer with the mark it should get. STACK re-checks them every time." | qtest |
| **Effort** | "How long an agent thinks before answering. More effort: slower, more careful, costs more." | reasoning effort |
| **Concierge / Planner / Author / Retriever** | "Concierge helps you find and choose. Planner agrees the plan with you and reviews the result. Author writes the question. Retriever picks the STACK reference pages the Author reads." | — |

---

## 3. Keyboard map (shown in Help › Keyboard and in every palette row)

| Keys | Action |
|---|---|
| Ctrl K | Command palette |
| Ctrl P | Open a question |
| Ctrl J / Ctrl \` | Toggle agent dock / bottom panel |
| Ctrl \\ | Split the editor area |
| Alt+1..5 | Rail: Questions, Uploads, Versions, Usage, Settings |
| Alt+Shift+1..4 | Layouts: Write, Edit, Review, Library |
| Ctrl S | Save version (asks where only when there is a real choice) |
| Ctrl Enter | Check with STACK (in an editor) / Send (in the message box) |
| Ctrl . | **Stop the run** (no confirmation: Stop is always safe) |
| Ctrl Shift Enter | Continue (at a build pause) |
| Alt R / Alt Shift R | Preview: new random variant / previous variant |
| Alt F | Preview: fill in correct responses |
| Ctrl Z / Ctrl Shift Z | Undo / redo in the focused field |
| Ctrl D | Compare this tab with its previous version |
| Ctrl Shift E | Download for Moodle |
| F2 | Rename (refused with a reason on a gitsync bank) |
| x / Shift-click | Select questions in the explorer for bulk actions |
| ? | Show shortcuts for the focused pane |

No single-letter shortcut fires while focus is in a text field. All are re-bindable in Settings › Keyboard.

---

## 4. Screens

Wireframes are at ~1440 px. Each says how it adapts at ~800 px (tablet). Below 600 px (phone) the app offers a
read-only preview and the run monitor with Stop only (see §9).

### S1. Sign in

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│                                                                                              │
│                         ◆ Workbench                                                          │
│                         Write STACK questions with AI help.                                   │
│                         Your questions stay in your own bank, with every version kept.        │
│                                                                                              │
│                         ┌──────────────────────────────────────┐                              │
│                         │  ⬤  Continue with GitHub              │   ← primary                 │
│                         └──────────────────────────────────────┘                              │
│                         ┌──────────────────────────────────────┐                              │
│                         │     Continue with Forgejo (soon)      │   ← disabled, honest          │
│                         └──────────────────────────────────────┘                              │
│                                                                                              │
│                         Signing in only tells us who you are. You choose                      │
│                         which question banks we may use in the next step.                     │
│                                                                                              │
│                         Terms · Privacy · What we store                                       │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```
- **Primary action:** Continue with GitHub.
- **States.** Loading: button shows "Waiting for GitHub…" with a spinner and a "Cancel" link. Error (user declined on
  GitHub): "You didn't give access on GitHub, so you're not signed in. Nothing was shared. [Try again]". Error (GitHub
  down): "GitHub isn't answering right now. Try again in a minute; your work is safe in your bank." Done: goes to
  onboarding (S2) on the first visit, to the Workbench afterwards.
- Identity and repo access are two steps (D7): signing in asks for identity only; S2 asks for bank access.
- Tablet: same, centred column.

### S2. First-visit setup (three steps, one screen, each step collapsible)

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ ◆ Workbench                                                   Set up later →  Michele P. ▾   │
├──────────────────────────────────────────────────────────────────────────────────────────────┤
│  Let's get you ready. Three steps, about two minutes.                                        │
│                                                                                              │
│  ① Your question bank                                                            ✓ Done      │
│     Linear algebra (Trieste) · github.com/…/linear-algebra-bank · 17 questions found         │
│                                                                                              │
│  ② How the agents get their AI model                                             ← open      │
│     ┌───────────────────────────────────────┐  ┌───────────────────────────────────────┐     │
│     │ ○ Use my own API key                   │  │ ○ Use the model access in my plan     │     │
│     │   You pay your AI provider directly.   │  │   We run the models and bill you       │     │
│     │   Works with Anthropic, xAI, DeepSeek, │  │   monthly. No key needed.              │     │
│     │   OpenRouter and others.               │  │   (shown only if the plan offers it)   │     │
│     └───────────────────────────────────────┘  └───────────────────────────────────────┘     │
│     Provider [ xAI ▾ ]   Key [ ••••••••••••••••••••••••••• ]  [ Test and save ]              │
│     We encrypt your key and never show it again, not even to you.                            │
│                                                                                              │
│  ③ Your Moodle import page (optional)                                            ○ Skip      │
│     Paste the link to your course's "Import questions" page, so "Download for Moodle"        │
│     can open it for you. We never connect to Moodle.                                         │
│     [ https://moodle.example.edu/question/bank/importquestions/import.php?courseid=… ]       │
│                                                                                              │
│                                                           [ Open the Workbench → ]           │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```
Step ① expanded (before it is done):

```
│  ① Your question bank                                                                        │
│     A bank is a shared collection of your questions that keeps every version. It lives in    │
│     a repository on GitHub, so colleagues can work on it with you.                           │
│                                                                                              │
│     [ Choose a bank on GitHub ]   ← primary      I don't have a bank yet: [ Create one ]      │
│                                                                                              │
│     Already using Moodle's gitsync plugin? Choose that repository; we'll recognise it and    │
│     keep its layout (one file per question under top/).                                     │
```
- **Primary action:** the first unfinished step's button; at the end, "Open the Workbench".
- **Choose a bank** opens GitHub's App install screen scoped to repositories the user picks (D7). Back in the app:
  "Looking at your bank… found 17 questions in 3 folders" (loading: a progress line per folder).
- **Create one:** name field ("Linear algebra exercises"), Private/Shared radio, "Create bank". Creates the repo with
  the native layout, an empty `questions/` folder and a README in plain words. NEEDS SERVICE: no bank-creation call
  exists (README step 3 is manual today).
- **Errors.** No questions found: "This repository has no questions we recognise yet. That's fine for a new bank. If
  it should have some, check it's the right repository. [Choose another] [Use it anyway]". No write permission: "You
  can read this bank but not save to it. You can still preview and download questions. Ask its owner for write
  access to save versions." Key rejected (step ②): "xAI didn't accept this key: it may be mistyped, expired or
  revoked. Nothing was saved. [Paste it again]". Key out of credit: "The key works, but the account has no credit.
  Top it up on xAI's website, then test again." Test unreachable: "We couldn't reach xAI to test the key. Save it
  anyway and we'll test it on first use? [Save untested] [Try again]".
- **Skipping step ②** is allowed: "You can browse, preview and edit by hand without a key. The agents need one."
- **Presets follow the keys you have.** With only an xAI key the "Recommended" preset must not route the Retriever to
  Claude Haiku 4.5, which today's recommended settings do (`agents/agent_settings.py:225-236`); see flag F3.
- Tablet: single column, steps stacked, same copy.

### S3. The Workbench, everyday expert layout ("Edit")

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│◆ │ Linear algebra (Trieste) ▾ │ [⌕ Search or do something…                         Ctrl K] │ ● Idle   │  ?  │ MP ▾               │
├──┼───────────────────────────┼─────────────────────────────────────────────────────────────────────┼───────────────────────────────┤
│▤ │ QUESTIONS       ⌕  ⇅  ⋯   │ U09.08 Gram-Schmidt  ●2 │ U07.02 Plane │ U06.13 det(A_λ) │  +        │ AGENTS                     ⋯ │
│  │ ▸ U03  Linear systems     │─────────────────────────────────────────────────────────────────────│ No agent is running.          │
│⇪ │ ▸ U04  Vector spaces      │ FIELDS                                  ┃ PREVIEW   v5 latest · ●2 unsaved│ Nothing is billed until you   │
│  │ ▸ U06  Determinants       │ ▾ Question variables                    ┃ 🎲 Variant 3 of 6 ▾  EN|IT  ↻     │ send a message.               │
│⟲ │ ▾ U09  Inner products     │   stack_include("contribl://rand_mat…   ┃                                    │                               │
│  │   U09.06 Orthogonal proj. │   vecs: matrix_to_cols(rand_invertib…   ┃ Let V ⊂ ℝ⁴ be the subspace         │ Looking at: U09.08 · v5       │
│$ │ ● U09.08 Gram-Schmidt  ★  │   …  (19 lines)                          ┃ spanned by v₁ = …, v₂ = …, v₃ = …  │ (+2 unsaved changes)          │
│  │   U09.07 Inner product…   │ ▸ Question text                 bilingual┃ Use the Gram-Schmidt process, with │                               │
│⚙ │ ▸ U10  Diagonalisation    │ ▸ General feedback                       ┃ respect to the canonical scalar    │ ┌───────────────────────────┐ │
│  │                           │ ▸ Inputs (1)            ans1 · matrix    ┃ product of ℝ⁴, to find an          │ │Ask for a new question, a  │ │
│  │ Filters: ▣ tag  ▣ status  │ ▾ Answer check prt_ans1   5 checks       ┃ orthonormal basis of V.            │ │change, or anything about  │ │
│  │                           │   Question value [1]  Feedback [Standard]┃ ┌────┬────┬────┐                   │ │this bank…                 │ │
│  │                           │   ┌ Check 1 ───────────────────────────┐ ┃ │    │    │    │  [ Check ]        │ │                           │ │
│  │                           │   │ AlgEquiv  ans1  vs  ta1            │ ┃ │    │    │    │                   │ └───────────────────────────┘ │
│  │                           │   │ true → score 1 · stop              │ ┃ │    │    │    │                   │ [Planner ▾]      [ Send ⏎ ]  │
│  │                           │   │ false → go to Check 2              │ ┃ └────┴────┴────┘                   │ Talking to: Concierge         │
│  │                           │   └────────────────────────────────────┘ ┃ [Fill in correct] [Start again]    │                               │
│  │                           │   ▸ Check 2  orthonormal = true          ┃                                    │                               │
│  │                           │   ▸ Check 3  orthogonal = true   0.5     ┃                                    │                               │
│  │                           │   ▸ Check 4  col12_ok = true     0.4     ┃                                    │                               │
│  │                           │   ▸ Check 5  col1_ok = true      0.25    ┃                                    │                               │
│  │                           │   [+ Add check]          Tree ⇲          ┃                                    │                               │
│  │                           │ ▸ Question tests (6)        all passing  ┃                                    │                               │
│  │                           │                  [Check with STACK] [■ Save version]                         │                               │
├──┴───────────────────────────┴───────────────────────────────────────────────────────────────────────┴───────────────────────────────┤
│ Up to date · fetched 2 min ago │ STACK ✓ │ Your keys: xAI, Anthropic │ U09.08 · 2 unsaved changes │ Looking at: U09.08 v5 │ ⌨ ?     │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```
- **Primary action of this view:** **Save version** (filled accent) when there are unsaved changes; otherwise **Check
  with STACK** is the filled one. Exactly one filled button per pane.
- "Check 1…5" are PRT nodes, numbered from 1 as today's tree is (`ui/prt_editor.py`, parity D6). The section title
  stays "Answer check prt_ans1" with the PRT name, because experts search by it.
- The explorer star (★) marks the open tab; ● marks unsaved changes.
- **Tablet (~800 px):** the rail turns into a bottom bar (Questions, Agents, Uploads, More); the explorer becomes a
  slide-over drawer; the editor area shows one pane with a segmented control **Fields | Preview | Tree | Agents**; the
  run pill + Stop stays in the top bar; the status bar shrinks to two items (STACK state, unsaved count).

### S4. Start tab (what a newcomer sees first; experts can pin or close it)

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│  Start                                                                                       │
│                                                                                              │
│  Good morning. What would you like to do?                                                    │
│                                                                                              │
│  ┌────────────────────────────┐ ┌────────────────────────────┐ ┌────────────────────────────┐ │
│  │ ✦ Make a new question      │ │ ▤ Open a question           │ │ ⇪ Start from my material   │ │
│  │ Describe it; the agents    │ │ Browse your bank, try it   │ │ Upload a PDF or notes and  │ │
│  │ plan it with you and build │ │ as a student, edit it by   │ │ make questions from an     │ │
│  │ it.                        │ │ hand. Free: no AI used.    │ │ exercise.                  │ │
│  └────────────────────────────┘ └────────────────────────────┘ └────────────────────────────┘ │
│                                                                                              │
│  Recently open:  U09.08 Gram-Schmidt · U07.02 Plane through P · Factorise a monic quadratic  │
│  Tip: Ctrl K finds any action by name.                                                       │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```
- **Primary action:** none filled; three equal cards (this is the only view with three equal choices, by design: it is
  the fork in the road). "Make a new question" focuses the agent message box with a placeholder example taken from the
  bank: "e.g. A Cartesian equation of the plane through P parallel to a given plane, with a concept check, Italian and
  English".
- Empty bank: "Your bank is empty. Make your first question with the agents, or open an example to see what a STACK
  question looks like. [Open an example]" (opens `on-demand/quadratic_factoring.xml`, read-only, from our examples,
  never written to the user's bank).

### S5. Explorer and preview (browse, nothing billed, nothing created)

Library layout, the explorer as a table:

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ QUESTIONS · Linear algebra (Trieste)                    [⌕ filter: tag:U07  ]  View: ▤ tree  ☰ table   ↻ Fetch again │
├───┬──────────────────────────────────────────────────┬──────────────┬─────────┬─────────┬──────────┬───────────────────┤
│ ☐ │ Question                                          │ idnumber     │ Inputs  │ Checks  │ Versions │ State             │
├───┼──────────────────────────────────────────────────┼──────────────┼─────────┼─────────┼──────────┼───────────────────┤
│ ☐ │ U07.01 Determine a cartesian equation of a line   │ TS.AL.U7.01  │ 5       │ 5 (7)   │ 6        │ Published         │
│ ☑ │ U07.02 Determine a cartesian equation of the plane│ TS.AL.U7.02  │ 2       │ 2 (3)   │ 5        │ Draft open        │
│ ☑ │ U07.03 Parametric and Cartesian eq., skew lines   │ TS.AL.U7.03  │ 8       │ 8 (8)   │ 9        │ Published         │
│ ☐ │ U07.04 Parametric and cartesian eq. of a line     │ no idnumber  │ 4       │ 4 (5)   │ 3        │ Published         │
├───┴──────────────────────────────────────────────────┴──────────────┴─────────┴─────────┴──────────┴───────────────────┤
│ 2 selected:  [Download for Moodle]  [Check with STACK]  [Tags…]  [Compare]  [Ask the agents about these…]   Esc clears│
└──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```
"Checks 5 (7)" = 5 answer checks with 7 check nodes in total (from `ground_content.md` §1.2 for U07.01: 2+1+1+2+1).
idnumbers, version counts and states in the table are examples (idnumbers in the bank's TS.AL.U… style from the
memory notes), not read from the bank.

Preview pane (opened by Enter or a click; **opening never sends anything to an agent and never creates a draft**,
Michele 2026-09-29, `ui/navigation_row.py:37-45`):

```
┌ PREVIEW · U07.02 Determine a cartesian equation of the plane ───────────────────────────────────────────────┐
│ Version 5 (latest) · TS.AL.U7.02 · tags: U07, planes        🎲 Variant 2 of 5 ▾   Language: EN | IT  ⋯       │
├─────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Determine a Cartesian equation of the plane in A³(ℝ) containing the point P = (…) and parallel to the plane │
│ p: … = 0.                                                                                                    │
│ Enter your answer as an equation in x, y, z (for example a x + b y + c z + d = 0):                          │
│ [ 2*x-y+3*z-7=0                ]                                                                             │
│   Your last answer was interpreted as: 2x − y + 3z − 7 = 0                       ← live validation, ~1 s     │
│ ─────────────────────────────────────────────────────────────────────────────────────────────────────────── │
│ Concept check. Two distinct planes in space are parallel if and only if:                                    │
│ [ their normal vectors are proportional (same normal direction)          ▾ ]                                 │
│                                                                                                              │
│ [ Check ]   Fill in correct responses · Start again · New random variant                                    │
│ ─────────────────────────────────────────────────────────────────────────────────────────────────────────── │
│ Partially correct · 0.5 / 1   "Your plane has the correct normal direction (it is parallel to the required  │
│ plane), but it does not pass through P. Check the constant term."                                           │
│ ▸ Technical information (seed, teacher's answers, score per answer check)                                    │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```
- The answer `2*x-y+3*z-7=0` and the shown feedback are **illustrative**: the feedback text is prt_ans1 check 2's real
  true-feedback, but which variant makes that answer half-right was not computed.
- **Primary action:** Check (STACK's own button, kept as STACK names it in Moodle).
- **States.** Loading: the old render stays and crossfades to the new (today's E3 behaviour). Error, question doesn't
  build: "STACK couldn't build this version: Error(s) in question-variables: … [Show the line] [Open in editor]" (the
  real 500 message is readable through our proxy, `ground_content.md` §2.3). Error, checker down: "The STACK checker
  isn't answering, so the preview can't run. Your question is fine; try again in a minute. [Retry]". Empty question:
  "Nothing to show: this question has no text yet."
- **Versions** in the header dropdown: "v5 ★ latest · 2026-09-30", "v4 · 2026-09-19", …, "Draft #2 (not published)".
  Badges keep today's colours: green latest, orange "Version 2 of 5 — not the latest", blue draft, violet "Your
  unsaved edit" (parity E6).
- **Language**: the proxy sends a fixed `Accept-Language: en` and keeps the `[[lang]]` renaming trick, or a German
  browser sees the Italian block (`ground_content.md` §2.7). This is a server rule, not a UI one, but the picker is
  wrong without it.
- Tablet: one pane; the variant and language pickers fold into a "⋯ Variant, language" menu.

### S6. The agent dock: planning conversation

```
┌ AGENTS ───────────────────────────────────────── Planner ● ┐
│ ◇ C  Concierge                                             │
│   Which bank? You have Linear algebra (Trieste) and Ghana  │
│   Additional Maths. I'll hand you to the Planner once we   │
│   know what you want.                                      │
│ ─ You                                                       │
│   New question in Linear algebra: Cartesian equation of    │
│   the plane through P parallel to a given plane in A³(ℝ),  │
│   randomised, with a concept-check dropdown. IT and EN.    │
│ ⇢ Handed over to the Planner for a new question            │
│ ▾ P  Planner · thinking (12 s)                       ▴ hide │
│ │ The user wants an affine (no metric) treatment: parallel │
│ │ planes ⇔ same normal direction. Point P must not lie on  │
│ │ p, otherwise the answer plane equals p…                  │
│ ◇ P  Planner                                                │
│   Here's the plan:                                         │
│   ┌ Plan · U07.02 (new) ─────────────────────── v1 ┐       │
│   │ 1. Random unimodular integer matrix → two      │       │
│   │    independent direction vectors k1, k2.       │       │
│   │ 2. Plane p through a random Q; P random, not   │       │
│   │    on p (redraw until it isn't).               │       │
│   │ 3. Part 1: algebraic input, any non-zero       │       │
│   │    multiple accepted; half marks for the right │       │
│   │    normal with the wrong constant.             │       │
│   │ 4. Concept check: dropdown, 4 shuffled options │       │
│   │ 5. Italian and English.  Penalty 0.            │       │
│   │                     [Open plan in a tab ⇱]     │       │
│   └────────────────────────────────────────────────┘       │
│   Shall I build it?                                        │
│                                                            │
│ ┌────────────────────────────────────────────────────────┐ │
│ │ Yes, build it.                                         │ │
│ └────────────────────────────────────────────────────────┘ │
│ ⓘ Looking at: nothing selected            [ Send ⏎ ]       │
│ Talking to: Planner · Switch to Concierge                  │
└────────────────────────────────────────────────────────────┘
```
- The plan content paraphrases U07.02's real structure (`ground_content.md` §1.5 P2). Planner's real phrasing will
  differ.
- **Primary action:** Send.
- **Thinking** is visible by default as a collapsible block above each reply (standing rule), streaming live while the
  agent thinks, pinned to its newest line, scrollable back (today: `ui/chat_panel.py:120-170`). Per-user setting
  "Thinking: open / folded / hidden" — default open; hidden still leaves a "▸ thought for 12 s" line so it is never
  invisible by accident.
- **"Looking at" chip** above Send shows exactly what selection will travel with the next message (today's selection
  note, `agents/app_service.py:513-526`, B5). Click × to not send it this time.
- **Model control in the dock header:** "Planner ●" opens a small popover: model (Grok 4.6 ▾) · effort
  (low / **medium** / high) · "Applies from the Planner's next turn". Same per agent for Author and Retriever under
  "⋯ Agents". This is the expert's per-agent control without leaving the conversation (parity F2).
- **Switch to Concierge** while a Planner session is live asks once: "Leave the Planner on U07.02? The draft stays
  saved and you can come back. [Yes, leave] [Stay]" (the one confirmation, parity B8).
- States: before any agent: "No agent is running. Browse, preview and edit freely — nothing is billed. [Start with
  the Concierge] [Plan a change to U09.08 with the Planner]" (second button only when a question is open, parity C1).
  Error: see §5 flow 9.

### S7. Build in progress (dock + draft tab + bottom panel)

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│◆ │ Linear algebra (Trieste) ▾ │ [⌕ Search or do something…   Ctrl K] │ ● Author is writing the draft · round 1 of 3  [■ Stop]  │ MP │
├──┼─────────────────────────────────────────────────────────────────────────────────────────────┼──────────────────────────────────┤
│  │ U07.02 Plane (new) · Draft #1 · being built — read-only           ⇆ Compare  │ Preview ▸     │ AGENTS · building U07.02     ⋯ │
│  │─────────────────────────────────────────────────────────────────────────────────────────────│ ┌ Build ─────────────────────┐ │
│  │ FIELDS (filling in as the Author writes)        ┃ PREVIEW                                   │ │ Round 1 of 3               │ │
│  │ ▾ Question variables          ✎ just changed    ┃  Waiting for the first complete draft…    │ │ ✓ Reference pages chosen   │ │
│  │   L: matrix([1, 0, 0],[rand(7)-3, 1, 0],…       ┃                                           │ │   Matrix_input · Multiple_ │ │
│  │   U: matrix([1, rand(7)-3, rand(7)-3],…         ┃                                           │ │   choice_input · Languages │ │
│  │   M: L.U;                                       ┃                                           │ │ ● Author is writing  0:48  │ │
│  │   k1: col(M, 1);                                ┃                                           │ │ ○ Put the draft together   │ │
│  │ ▸ Question text                ✎                ┃                                           │ │ ○ Check with STACK         │ │
│  │ ▸ Inputs (2)                                    ┃                                           │ │ ○ Planner reviews          │ │
│  │ ▸ Answer checks (2)                             ┃                                           │ └────────────────────────────┘ │
│  │ ▸ Question tests (…)                            ┃                                           │ ▾ A Author · thinking (live)   │
│  │                                                                                             │ │ …the concept check needs   │
│  │                                                                                             │ │ castext() per option so    │
│  │─────────────────────────────────────────────────────────────────────────────────────────────│ │ each label is bilingual…▌  │
│  │ CHECKS │ QUESTION TESTS │ RUN LOG ● │ PROBLEMS                                               │                                │
│  │ 10:02:11  Planner   Plan locked in                                                          │ ⏸ Pause after each round  ☐   │
│  │ 10:02:12  —         Build round 1 of 3 starts                                               │                                │
│  │ 10:02:15  Retriever chose: Matrix_input.md, Multiple_choice_input.md, Languages.md         │ You can keep working on other  │
│  │ 10:02:20  Author    writing the draft…                                                      │ questions while this builds.   │
├──┴─────────────────────────────────────────────────────────────────────────────────────────────┴────────────────────────────────┤
│ Up to date │ STACK ✓ │ Your keys: xAI, Anthropic │ Draft is read-only while the Author builds │ ⌨ ?                            │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```
- **Primary action:** none filled; **Stop** is the only accent-outlined control (red outline, white fill) and it lives
  in the top bar, so it is the same place whatever pane is open. Ctrl . works everywhere.
- Sheet names are real files under `reference/stack-docs/cheat-sheets/Authoring/` (`Inputs/Matrix_input.md`,
  `Inputs/Multiple_choice_input.md`, `Languages.md`); which ones the Retriever picks in a real run is **not known**
  here. The Retriever's replies are hidden in the chat (parity C3) but its choice is one line in the Run log.
- The "Fields filling in as the Author writes" view is only possible when the Author's output arrives in pieces.
  Today a draft arrives whole at `draft_ready` (`ground_parity.md` E1). **NEEDS SERVICE** for live filling; the
  fallback (works today) is "Waiting for the draft…" and the whole draft appears at once with the changed sections
  marked ✎.
- **"Pause after each round" (opt-in, default off)**: see flag F1. Today the pipeline pauses between rounds only when
  the Planner has just changed an agent setting (`agents/planned_authoring.py:615-690`, Michele's 2026-07-19 decision
  to remove the unconditional pause).
- Tablet: dock becomes a full-height sheet opened from the run pill; the build card collapses to one line "Round 1 of
  3 · Author is writing · 0:48".

### S8. Review: the Planner's review and the user's decision

```
┌ REVIEW · U07.02 Plane (new) · Draft #2 ─────────────────────────────────────────┐┌ AGENTS ───────────────────────────────┐
│ PREVIEW (Draft #2)  🎲 1 of 5 ▾ EN|IT ┃ COMPARE  Draft #1 → Draft #2      ±12 lines ││ ◇ P Planner                            │
│                                     ┃ ▾ Question variables                        ││   The draft passed STACK's checks in   │
│ Determine a Cartesian equation of   ┃   - P: rand(matrix([4],[4],[4]));           ││   round 2. Round 1 failed on the       │
│ the plane in A³(ℝ) containing the   ┃   + P: rand(matrix([4],[4],[4]));           ││   question variables (STACK's words    │
│ point P = (…) and parallel to the   ┃   + while P=Q or is(expand(determinant(     ││   are in the Run log).                 │
│ plane p: … = 0.                     ┃   +   addcol(P-Q, k1, k2)))=0) do P: rand(…││   One test needs your call (below).    │
│ [                    ]              ┃ ▸ Answer check prt_ans1   unchanged         ││   I'd approve once that's settled.     │
│ Concept check. Two distinct planes… ┃ ▸ Question tests          +1 test           ││                                        │
│ [ … ▾ ]                             ┃                                             ││ ┌ Your decision ─────────────────────┐ │
│ [Check] Fill in correct · New var.  ┃                                             ││ │ Test results to settle (1)          │ │
├─────────────────────────────────────┸─────────────────────────────────────────────┤│ │ Test 4 · Wrong normal direction —   │ │
│ QUESTION TESTS (5)  ▾ expanded for review                                         ││ │ fully wrong                          │ │
│ ✓ 1 Exact correct equation and correct concept-check option   score 1   check 1 T ││ │ The test expected: score 0           │ │
│ ✓ 2 Nonzero scalar multiple of the correct equation           score 1   check 1 T ││ │ STACK gave:        score 0.5 (chk 2) │ │
│ ✓ 3 Correct normal direction but wrong constant — half credit score 0.5 check 2 T ││ │ ( ) That's what I want               │ │
│ ? 4 Wrong normal direction — fully wrong          expected 0  got 0.5  check 2 T  ││ │ ( ) That's a marking mistake         │ │
│ ✓ 5 Concept check: "share exactly one line" distractor        score 0   check 1 F ││ │                                      │ │
│                                                                                   ││ │ [ Approve and publish ]  ← primary   │ │
│                                                                                   ││ │ Ask for changes… · Pause · Give up   │ │
└───────────────────────────────────────────────────────────────────────────────────┘│ └──────────────────────────────────────┘ │
                                                                                     └────────────────────────────────────────┘
```
- The diff shows a real piece of U07.02 (the `while` redraw of P) as an **illustrative** round-1→round-2 change; test
  descriptions are U07.02's real QTEST descriptions; the "expected 0, got 0.5" observation on test 4 is
  **illustrative** (not from a run). Scores are shown without PENALTY figures (penalty 0).
- Checks are numbered from 1 in the UI; the "check 2 T" label corresponds to STACK's `NODE1-T`. With "Show technical
  names" on, the raw `NODE1-T` appears in grey.
- **Why the decision card is in the dock and not in the main area:** the decision belongs to the conversation with
  the Planner (the Planner records it through `submit_review_decision`, `agents/planner.py:815-870`), and the main area
  stays free for looking at the draft.
- **The four decisions in teacher words** (mapping to APPROVE / REJECT / PAUSE / ABANDON, `agents/planner.py:820-835`):
  - **Approve and publish** — "Put this draft into the bank." Disabled until every test result is settled, with the
    reason under it: "Settle 1 test result first" (APPROVE needs every verdict 'intended', `agents/planner.py:564-567`,
    `:860-870`). Disabled after a failed build: "The last build didn't pass STACK's checks, so there's nothing to
    approve. Ask for changes or pause." (`agents/planner.py:575-578`).
  - **Ask for changes…** — opens a text box prefilled with nothing, "What should the Author change?", and a checkbox
    "Start from this draft (recommended)" (= `keep_draft`). A "That's a marking mistake" verdict is added to the
    message automatically.
  - **Pause** — "Keep everything as a draft and come back later."
  - **Give up on this question** — in the "⋯" overflow, asks once: "Discard this draft? The published version (if any)
    is not touched."
- **How a click travels (works with today's service):** the card composes a plain message in the user's name, shown in
  the chat as the user's message ("Approve. Test 4: that's what I want."), and sends it as an ordinary reply. The
  Planner records the decision from it in the same reply (`agents/planner.py:586-590`, "call submit_review_decision in
  that same reply"). So the card is a shortcut for typing, not a second decision path. A direct structured call would
  be faster and could not be misread; **NEEDS SERVICE** and a decision with Michele (flag F6).
- Typing a decision in the chat stays possible ("approve it but rename to U07.02b" is a conversation, not a button).

### S9. Edit by hand: the Moodle-like structured editor with the PRT tree

Edit layout on U09.08, PRT section open, tree split below:

```
┌ U09.08 Bilinearity Orthonormal basis · FIELDS ──────────────────────── v5 latest · ●3 unsaved ┐┌ TREE · prt_ans1 ──────────────┐
│ ▸ Question variables (19 lines)                                                             ││                                │
│ ▸ Question text                                                     bilingual · IT EN       ││   ┌───────────┐                │
│ ▸ General feedback                                                                          ││   │ 1 ans1    │                │
│ ▸ Inputs (1)   ans1 · Matrix                                                                ││   │ =ta1      │──T──▶ 1 ■      │
│ ▾ Answer check  prt_ans1                                                         ⋯ Delete   ││   └────┬──────┘                │
│   Question value [ 1 ]   Auto-simplify [ Yes ▾]   Feedback style [ Standard ▾]              ││        F                       │
│   ▸ Feedback variables (7 lines)  gram, spanV, orthonormal, offsum, orthogonal, col1_ok, …  ││   ┌────▼──────┐                │
│   ┌──────────────────────────────────────────────────────────────────────────────────────┐  ││   │ 2 ortho-  │──T──▶ 1 ■      │
│   │ Check 3                                            ▴ ▾   ⧉ Duplicate   🗑 Delete      │  ││   │ normal    │                │
│   │ Answer test [ AlgEquiv ▾ ]  Student [ orthogonal    ]  Teacher [ true         ]       │  ││   └────┬──────┘                │
│   │ Description [ Orthogonal and spanning V, not normalised        ]   Quiet [ No ▾ ]     │  ││        F                       │
│   │ ┌ When true ─────────────────────────────┐ ┌ When false ────────────────────────────┐ │  ││   ┌────▼──────┐                │
│   │ │ Score [=▾][ 0.5 ]  Penalty [ 0 ]       │ │ Score [=▾][ 0   ]  Penalty [ 0 ]      │ │  ││   │ 3 ortho-  │──T──▶ 0.5 ■    │
│   │ │ Next  [ Stop ▾ ]                       │ │ Next  [ Check 4 ▾ ]                   │ │  ││   │ gonal  ●  │                │
│   │ │ Note  prt_ans1-3-T (automatic)         │ │ Note  prt_ans1-3-F (automatic)        │ │  ││   └────┬──────┘                │
│   │ │ Feedback  EN│IT                        │ │ Feedback  EN│IT                       │ │  ││        F                       │
│   │ │ Your vectors are orthogonal and span   │ │ (none)                                │ │  ││   ┌────▼──────┐                │
│   │ │ \(V\), but they are not normalised     │ │                                       │ │  ││   │ 4 col12_ok│──T──▶ 0.4 ■    │
│   │ │ (each should have length \(1\)).       │ │                                       │ │  ││   └────┬──────┘                │
│   │ └────────────────────────────────────────┘ └───────────────────────────────────────┘ │  ││        F                       │
│   │ ↶ Undo · ⟲ Back to last save                                                          │  ││   ┌────▼──────┐                │
│   └──────────────────────────────────────────────────────────────────────────────────────┘  ││   │ 5 col1_ok │──T──▶ 0.25 ■   │
│   ▸ Check 1  AlgEquiv  ans1 vs ta1        T: 1 stop      F: → 2                             ││   └────┬──────┘                │
│   ▸ Check 2  AlgEquiv  orthonormal vs true T: 1 stop     F: → 3                             ││        F──▶ 0 ■                │
│   ▸ Check 4  AlgEquiv  col12_ok vs true   T: 0.4 stop    F: → 5                             ││                                │
│   ▸ Check 5  AlgEquiv  col1_ok vs true    T: 0.25 stop   F: 0 stop                          ││  Click a box to edit it.       │
│   [ + Add check ]                                                                           ││  ● = being edited              │
│ ▸ Question tests (6)                                          6 passing at last check      ││                                │
│ ⚠ 1 problem  ·  ↶ Undo all  ·  ⟲ All back to last save   [Check with STACK]  [■ Save version]││                                │
└─────────────────────────────────────────────────────────────────────────────────────────────┘└────────────────────────────────┘
```
- Structure from U09.08's real PRT (`ground_content.md` §1.5 P3): 5 nodes, true scores 1 / 1 / 0.5 / 0.4 / 0.25,
  last false 0, feedback text quoted. Check 1's student answer shows **ans1**, not blank (the fields shorthand "no SANS"
  means the input itself, `ground_content.md` §1.4). Penalty fields show **0**, not "default" (today's placeholder says
  "default", `ui/prt_editor.py` per parity D6; house rule says 0). Check 3's "Description" text is **illustrative**
  (the fields file has none).
- The reference copy's FALSESCORE 1 on nodes 0 and 1 is dropped in this mockup because under "=" mode the later nodes
  overwrite it (`ground_content.md` §1.5, UNVERIFIED score mode); the editor would show what the file says.
- **One row per check, collapsed to a one-line summary** (test · student vs teacher · true outcome · false outcome);
  the open one shows Moodle's full form (answer tests in Moodle's order, `ui/prt_editor.py:38-54`; score modes
  `= + -`; feedback styles Formative/Standard/Compact/Symbol only, `:55-56`).
- **The tree is a live, clickable graph**, green T edges solid, red F edges dashed (colour is never the only cue),
  score at each stop, unreachable checks drawn hatched with a warning ("Check 6 can't be reached from Check 1").
- **Add check** adds a copy of the last check's comparison, unconnected, and the tree shows it hatched until a "Next"
  points to it (today's behaviour, parity D6). **Delete** on the last check is disabled: "An answer check needs at
  least one check." Delete answer check (⋯ menu) asks: "Delete answer check prt_ans1 and its 5 checks? Its
  [[feedback:prt_ans1]] tag stays in the question text until you remove it."
- **Inputs** use the same form pattern: each key a label, its value editable, Moodle's dropdown values (TYPE,
  ANSWERTEST, INSERTSTARS…), "+ Add a setting" for missing keys (parity D7). Typing `[[input:ans2]]` in the question
  text adds an Input ans2 with a notice "Added input ans2 (algebraic). Change its type below." (parity D8).
- **Question tests collapsed** with a count and status in the header ("6 passing at last check"); expanded, one tab per
  test with Description, inputs, expected result per answer check (standing rule).
- **Source view** (another pane, or Ctrl Shift S) shows the import-safe XML in a code editor with syntax colours for
  `[[…]]`, `{@…@}`, LaTeX and HTML (parity D5), editable, round-tripping to Fields. NEEDS SERVICE: a fields↔XML
  endpoint (`agents/human_edit.py` functions, gap 16-17 in `ground_parity.md` §3).
- **Live validation:** each field is parsed as you leave it; the preview pane follows edits after a ~300 ms pause
  (parity D10). A problem shows in the bottom "⚠ 1 problem" chip, which opens the Problems panel: "Check 4 → Next
  points to Check 7, which doesn't exist. [Go to Check 4]". The last good preview stays on screen, marked "Preview
  shows your last edit that built".
- **Undo** per field (Ctrl Z), "Back to last save" per field, "All back to last save" for the question (parity D9).
- **Read-only while the Author builds this question:** "The Author is building this question — the fields are
  read-only until it finishes. [Open a copy to compare]" (parity D3). Other questions stay editable.
- Tablet: tree becomes a "Tree" segment; check rows stay one line; the open check is a full-width sheet.

### S10. Save, versions, compare

Save (Ctrl S). When there is no real choice, there is no dialog: a toast says **"Saved as version 6 (draft) of
U09.08. [Undo save] [Publish…]"**. A dialog appears only when the save needs a choice (today's `save_needs_a_choice`,
`agents/app_service.py:598-605`):

```
┌ Save U09.08 ─────────────────────────────────────────────────────────────────┐
│ This question already has a draft that isn't published yet.                 │
│ Where should your changes go?                                                │
│                                                                              │
│ (●) Add to the open draft  "Gram-Schmidt regrade" · started 2026-08-19       │
│ ( ) Start a new draft from the published version (v5)                        │
│                                                                              │
│ ⚠ The open draft has changes you haven't seen (draft #3). Saving here will   │
│   replace them. [Compare first]                                              │
│                                                                              │
│ Note for the history (optional) [ Penalty 0 on every check               ]  │
│                                                        [Cancel] [Save]       │
└──────────────────────────────────────────────────────────────────────────────┘
```
- "Gram-Schmidt regrade" as a draft name is **illustrative**.
- **Publish…** asks: "Publish draft to the bank's main collection? Colleagues will see this version from now on. The
  previous version stays in the history." **NEEDS SERVICE**: today a hand edit's draft is published only through the
  Planner's APPROVE or the agents' merge tool (`merge_branch_to_main`, listed in `ui/run_status.py` tool doings); there
  is no direct publish call on the service.
- **What "save" means, in teacher words, shown once in the toast's "What's a draft?" link:** "Saving keeps a new
  version in your bank. Until you publish it, it's a draft: colleagues still see the published version. Every version
  stays in the history, so nothing is ever lost." With "Show technical names": "commit a1b2c3d on branch
  human-edit/u09-08 · PR #84".
- **No branch or PR before Save** (standing rule). Opening, previewing and editing create nothing.
- **Versions panel** (Alt+3): a vertical history per question, with Published / Draft / Your unsaved edit lanes;
  select two and press Ctrl D to compare. **Compare** is a per-section diff in Fields terms ("Answer check prt_ans2 ›
  Check 2 › When true › Score: 0.5 → 1") with a raw XML diff one toggle away. Example (real rule, real node): U06.13
  `prt_ans2` node 1 TRUESCORE 0.5 → 1, the follow-through conversion the house rules ask for (`ground_content.md`
  §1.4).
- **Errors.** No permission: "You can't save to this bank: your GitHub account can read it but not write to it. Your
  changes are still here. [Download for Moodle instead] [Copy the bank to your account]" (fork: NEEDS SERVICE).
  Push failed (bank changed meanwhile): "Someone saved a newer version of U09.08 while you were editing. [Compare
  theirs with yours] [Save mine as a new draft]". Gitsync bank, rename: "This bank is kept in step with Moodle by the
  gitsync plugin, so questions are renamed in Moodle, not here." Network lost: the Save button reads "Save (waiting
  for connection)" and the changes stay in the browser.

### S11. Export to Moodle

```
┌ Download for Moodle ─────────────────────────────────────────────────────────┐
│ 2 questions · U07.02, U07.03 · published versions                            │
│ One file: linear-algebra-U07-2026-10-03.xml (Moodle XML, ready to import)    │
│                                                                              │
│ [⬇ Download]                                                                 │
│                                                                              │
│ Next: in Moodle, open your course's question bank › Import, choose           │
│ "Moodle XML format", and upload this file.                                   │
│ [Open my Moodle import page ↗]   (the link you saved in Settings)            │
│                                                                              │
│ We never connect to Moodle: the upload is yours to do.                       │
└──────────────────────────────────────────────────────────────────────────────┘
```
- **Primary action:** Download. The file is always the import-safe (expanded) form; the version picker defaults to
  published, with "Use my unsaved edit" for a single open question (parity D16).
- No import link saved: "Add your Moodle import page in Settings and this button will open it. [Add it]".
- Errors: a question that doesn't build: "U07.03 doesn't pass STACK's checks, so Moodle would likely refuse it.
  [Download the others] [Open U07.03]". Missing `[[validation:x]]` for an input (memory: Moodle rejects the import, the
  STACK-API does not catch it): "ans2 has no [[validation:ans2]] tag; Moodle refuses such questions. [Add it for me]
  [Go there]".
- Filename format is **illustrative**.

### S12. Uploads library

```
┌ UPLOADS ──────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ Your material, for the agents to read. Only you (and the agents you run) can see it.     [ ⇪ Upload files ]  │
├───────────────────────────────────────────┬──────────┬─────────────────────────┬──────────────────────┬──────┤
│ File                                      │ Pages    │ Status                  │ Seen by              │      │
├───────────────────────────────────────────┼──────────┼─────────────────────────┼──────────────────────┼──────┤
│ cap9_metodi.pdf                            │ 14       │ ✓ Ready                 │ Planner (2 runs)     │ ⋯    │
│ Sequences_and_inequalities.tex             │ —        │ ◐ Indexing… 60%         │ —                    │ ⋯    │
│ scan_esercizi.pdf                          │ 6        │ ⚠ No text found         │ —                    │ ⋯    │
└───────────────────────────────────────────┴──────────┴─────────────────────────┴──────────────────────┴──────┘
│ Drop files here · PDF, LaTeX (.tex), Markdown, plain text · up to N MB each (limit to be set)                 │
```
- File names echo material in the memory notes (`cap9_metodi.md` exists as Markdown; PDF form, page count and run
  counts are **illustrative**).
- **Primary action:** Upload files.
- **States per file:** Uploading (bar) → Reading text → Indexing → **Ready**. Errors: "No text found: this PDF looks
  like scanned pages. Upload a version with text, or paste the exercise into the chat." "Couldn't read this file:
  it's password-protected." "Too big: split it or upload only the chapters you need."
- **Use as context:** in the agent box, type **@** to attach: "@cap9_metodi.pdf make a question from exercise 3".
  The chip shows the file; the agents get the passages the search finds, and the Run log says what was read:
  "Planner read cap9_metodi.pdf, pages 4–5 (exercise 3)."
- **Which agent saw which file:** the "Seen by" column, and a per-file history (⋯ › History): run, date, agent, pages.
- **Delete:** "Delete cap9_metodi.pdf? Agents won't see it again. Questions already made from it are not affected."
- **First-upload notice** (once): "Files you attach are sent to the AI provider that runs the agents (with your own
  key: your provider). Upload only material you're allowed to use."
- **NEEDS SERVICE (all of it):** no upload, indexing or retrieval code exists in `agents/` today (D9 decided, not
  built); "Seen by" needs the agents to log which passages they used.
- Tablet: table becomes cards (name, status, seen by).

### S13. Command palette

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ > effort                                                                      │
├──────────────────────────────────────────────────────────────────────────────┤
│ Author: set effort…            low · medium · high       currently low       │
│ Planner: set effort…           low · medium · high       currently medium    │
│ Retriever: effort              Claude Haiku 4.5 takes no effort setting      │
│ Agents: reset to recommended                                                  │
├──────────────────────────────────────────────────────────────────────────────┤
│ Recent: Check with STACK (Ctrl ⏎) · Compare with previous version (Ctrl D)    │
└──────────────────────────────────────────────────────────────────────────────┘
```
- Effort levels come from each model's own list (`model_registry.effort_levels`, parity F2); the "low · medium · high"
  shown is **illustrative**. Defaults quoted from `agents/agent_settings.py:225-236`.
- Without a prefix the palette searches questions (all banks), actions and settings together; `>` = actions only, `@`
  = uploads, `#` = tags.
- Empty result: "Nothing called 'gramm'. Did you mean Gram-Schmidt (U09.08)?"

### S14. Settings (Alt+5)

Left list: **Account · Banks · AI models & keys · Agents · Workspace · Language · Moodle · Keyboard · Usage limits**.

AI models & keys:

```
┌ AI models & keys ───────────────────────────────────────────────────────────────────────────────┐
│ How the agents get a model:  (●) My own keys   ( ) Included in my plan                           │
│                                                                                                  │
│ Provider        Key                    Status                       Actions                       │
│ xAI             saved 2026-10-01        ✓ worked 3 min ago           Test · Replace · Delete       │
│ Anthropic       saved 2026-09-28        ✓ worked yesterday           Test · Replace · Delete       │
│ DeepSeek        —                      not set                      Add                           │
│ OpenRouter      —                      not set                      Add                           │
│ Other (OpenAI-compatible) —            not set                      Add endpoint…                 │
│                                                                                                  │
│ Keys are encrypted and never shown again, not even to you. To change one, replace it.            │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```
- **No key fragment is shown** (not even the last 4 characters), to keep D8 literal; see flag F7.
- Replace: "Paste the new xAI key. The old one is deleted as soon as the new one passes the test." Delete: "Delete the
  xAI key? Agents set to Grok 4.6 (Concierge, Planner, Author) won't run until you add a key or switch them."
- "Other (OpenAI-compatible)" asks for base URL, model id and key. **NEEDS SERVICE**: models are a fixed registry with
  a price table (`agents/agent_settings.py:133-152`); and only the Anthropic key is per session today, every other
  provider's key comes from the server environment (`agents/session.py:108-112`, `agents/backend_router.py:75-83`).

Agents:

```
┌ Agents ─────────────────────────────────────────────────────────────────────────────────────────┐
│ Preset  [ Recommended for your keys ▾ ]   Recommended · Faster and cheaper · More careful · Custom │
│                                                                                                  │
│ Agent       Model                          Effort                 Note                           │
│ Concierge   [ Grok 4.6              ▾]     [ low ▾]                                              │
│ Planner     [ Grok 4.6              ▾]     [ medium ▾]                                           │
│ Retriever   [ Claude Haiku 4.5      ▾]     takes no effort setting                               │
│ Author      [ Grok 4.6              ▾]     [ low ▾]          ☑ on   (off = plan and review only) │
│                                                                                                  │
│ Anthropic only: keep the agents' memory warm for [ 1 hour ▾]  (costs a bit more per start,       │
│ saves on long sittings)                                                                          │
│ Changes apply from each agent's next turn, also during a run.        [Reset to recommended]      │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```
- Model names and defaults are today's (`agents/model_registry.py:188-312`, `agents/agent_settings.py:225-236`); the
  cache setting is Anthropic-only (parity F1), so it appears only when an agent uses an Anthropic model.
- A model with no key is listed with "needs a DeepSeek key · Add" rather than hidden (parity F3), but a preset never
  picks it.
- **Workspace:** Show labels on the rail · Show technical names · Thinking open/folded/hidden · Density
  Comfortable/Compact · Show hints · Pause after each build round (default off).
- **Language:** interface language (EN, IT to start) separate from **"Languages your questions use"** (it, en): the
  first changes the app, the second sets the preview picker and the Planner's default (`ground_content.md` §2.7 point 4).
- **Banks:** list, default bank, "Connect another bank", "Disconnect" ("We stop using this bank. Nothing in it is
  deleted."). Layout shown per bank ("gitsync — synced with Moodle").
- **Moodle:** import page link per bank or per course (several allowed).

### S15. Usage

```
┌ Usage · October 2026 ─────────────────────────────────── [ By day ▾ ]  [ This month ▾ ]  ⬇ CSV ┐
│ With your own keys these are estimates from published prices; your provider's bill is exact.    │
│                                                                                                  │
│  ▁▂▅▃▁▁▇▂  (bars per day, one colour)                                  This month  ≈ $x.xx      │
│                                                                                                  │
│ By question                         Runs   Estimate     By agent        Share                    │
│ U07.02 Plane (new)                  2      ≈ $x.xx      Author          ███████ 61%              │
│ U09.08 Gram-Schmidt                 1      ≈ $x.xx      Planner         ███ 27%                  │
│ (browsing, no question)             3      ≈ $x.xx      Concierge       █ 9%                     │
│                                                         Retriever       ▏ 3%                     │
│ Monthly limit  [ $ 20 ]  When reached: (●) warn me  ( ) stop new runs                            │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```
- All figures are placeholders ($x.xx, percentages **illustrative**). Source data exists: `cost` events per call with
  agent, model, cost and seconds, when the model is priced (`agents/backend_router.py:177-186`).
- **Metered plan** variant: title "Your bill so far: $x.xx of $y included", "Hard limit: runs stop at $z; you'll be
  asked before going over", and the per-question table identical.
- **No cost during a run** (standing rule): the run pill, the dock and the build card never show money. Cost of a
  finished run appears here only, a few seconds after it ends.
- Empty: "Nothing used yet this month. Browsing, previewing and editing by hand are free."
- Error: "Usage is being counted and will appear shortly." (never a wrong number).
- Tablet: stacked; the chart keeps one colour, the agent split becomes a list.

---

## 5. The flows, step by step, with every state

### Flow 1. First visit

| Step | Screen | Empty | Working | Error, with a way out | Done |
|---|---|---|---|---|---|
| 1. Sign in | S1 | — | "Waiting for GitHub…" + Cancel | Declined / GitHub down (S1 copy) | → S2 |
| 2a. Connect a bank | S2 ① | "No bank yet" with two buttons | GitHub install screen; back: "Looking at your bank… found 17 questions in 3 folders" | No questions / read-only / repo gone ("This repository no longer exists or you've lost access. [Choose another]") | "✓ Linear algebra (Trieste) · 17 questions" |
| 2b. Create a bank | S2 ① | name field | "Creating Linear algebra exercises…" | Name taken: "You already have a repository with that name. [Use it] [Pick another name]" | "✓ New bank, empty. Make your first question next." |
| 3a. Add a key (BYOK) | S2 ② | provider + key field | "Testing the key with xAI…" | Rejected / no credit / unreachable / model not allowed ("This key can't use Grok 4.6. We'll pick another xAI model for you, or check your xAI account.") | "✓ xAI key saved. Agents will use Grok 4.6 (Concierge, Planner, Author) and Claude Haiku 4.5 (Retriever) — add an Anthropic key, or we'll use a Grok model for the Retriever." (flag F3) |
| 3b. Plan access (metered) | S2 ② | "Included in my plan" card | — | Plan inactive: "Your plan isn't active yet, so the agents can't run. Browsing and editing work. [See plans]" | "✓ Agents will use the models in your plan." |
| 3c. Skip | S2 | — | — | — | Workbench opens; the agent box says "Add an API key to use the agents. [Add key]" |
| 4. Moodle link | S2 ③ | optional | — | Not a link: "That doesn't look like a web address." | saved |
| 5. Workbench | S4 | Start tab | — | — | — |

### Flow 2. Browse a bank and preview a question

1. **Explorer** loads: "Reading your bank…" skeleton rows; done: tree by folder (U03, U04, …) or table (S5).
   Empty bank: S4 empty copy. Error: "We couldn't read this bank: GitHub says it's unavailable. [Try again] [Choose
   another bank]". Stale list: "Fetched 2 h ago · ↻ Fetch again" in the explorer header (today's B3 cache).
2. **Filter** by typing (name, idnumber, tag; `tag:U07`). No match: "No question matches 'tag:U12'. [Clear filter]".
3. **Open** (Enter / click): a Preview tab. Nothing sent, nothing created; the status bar's "Looking at" updates.
4. **Try it as a student**: type an answer; validation under the input after a typing pause ("Your last answer was
   interpreted as: …"), Check → score + verdict label + feedback (S5). Matrix inputs are a grid; dropdowns,
   checkboxes, Parsons blocks (U3.08) and JSXGraph (the Venn question, `venn_diagram_randomised_jsxgraph.xml`) render
   as in Moodle through the proxy.
5. **Variants**: "🎲 Variant 2 of 5" lists the question's deployed seeds (Venn: 5); a question without deployed seeds
   shows "🎲 Seed 1 ▸" stepping 1, 2, 3 (parity E4). Alt R next variant.
6. **Versions**: header dropdown; picking v3 shows "Version 3 of 5 — not the latest" (orange) and "Go to latest".
7. **Technical information** (collapsed): seed, question note, each input's teacher answer, score the teacher's
   answers get per answer check, red if below full marks (parity E7).
8. States: preview loading (keeps old, crossfades), build error with STACK's message, checker down (S5 copy), "This
   question has no text yet".

### Flow 3. Ask the agents for a new question

1. **Start**: Start tab "Make a new question" or Ctrl J. Before the first message: "No agent is running… nothing is
   billed" (parity C1). The Concierge's opening line is computed, not a model call (`agents/concierge_session.py:100`).
2. **Concierge**: user describes the question. Working: run pill "● Concierge is thinking"; thinking streams in the
   dock; Stop available. The Concierge resolves the bank (enum of configured banks, no "which bank" round).
3. **Hand-over** status line: "⇢ Handed over to the Planner for a new question in Linear algebra (Trieste)".
4. **Planning conversation** (S6): Planner proposes a plan card; user refines in words; the plan card versions (v1,
   v2) with a diff toggle. Done: "Plan locked in" status line.
5. **Build** (S7 + §6): run pill shows the plain activity line from `ui/run_status.py` ("Author is writing the draft
   (build round 1 of 3)…"); build card lists steps; draft tab opens read-only; bottom panel Run log.
6. **Pause between rounds**: when the Planner has just changed a setting (today's only trigger), the build card turns
   amber: "Continuing with author=off, as just agreed — round 2 starts next. [Continue ▶] (Ctrl Shift Enter) · change a
   setting first". With the opt-in "Pause after each round": "Round 1 finished: STACK found a problem in the question
   variables. The Author will try again. [Continue ▶] · Ask for something different · Stop" (flag F1).
7. **Stop at any moment**: Ctrl . or the top-bar button. "Stopping… the STACK check in progress finishes first"
   (a STACK check or git step finishes before Stop takes, `agents/app_service.py:210`) → "Stopped. Nothing more runs
   or is billed. What was already saved stays in its draft. [Start a new sitting]".
8. **Review** (S8): Planner's review message, test results to settle, decision card. Approve → "Publishing to the
   bank…" → "✓ U07.02 published as version 1. [Download for Moodle] [Make another]". Ask for changes → a new round
   with the user's words as feedback. Pause → "Paused: everything so far is saved as a draft, to pick up later"
   (wording from `ui/run_status.py` `_SESSION_ENDINGS`). Give up → "Abandoned after review; what was built was
   discarded".
9. **Failed build** (3 rounds without passing): the build card turns red: "The draft didn't pass STACK's checks after
   3 rounds. The same problem came back each time: [STACK's words]. The Planner suggests a person looks at it." Actions:
   **Open the draft in the editor** (primary) · Ask for changes · Pause. (Planner rule: same error repeating → stop and
   get a person, `agents/planner.py:557-560`.)
10. **Finished sitting**: "Finished. This sitting's questions: U07.02: approved and merged into the bank" (parity
    C11, reworded "published to the bank").

### Flow 4. Edit by hand

1. Open a question → Fields view (S9); question variables first, every section collapsed except the one last used
   for this question (remembered per user).
2. Edit a field: preview follows after a pause; "● 1 unsaved change" in the tab and status bar.
3. PRT: open a check, change its score, add/delete checks, watch the tree; unreachable check warning.
4. Live validation: the Problems chip, with "Go to" links; the preview keeps the last edit that built.
5. **Check with STACK** (Ctrl Enter): "Checking with STACK…" (typically under a second, `ground_content.md` §2.4;
   1.3 s for the Parsons question) → "✓ Passed: 6 question tests" or "✗ STACK found 2 problems: …" each with "Go
   to". Checker down: "The STACK checker isn't answering. Your edits are safe here; check again in a minute."
6. Undo per field / all back to last save.
7. While an agent is building **this** question: read-only notice (S9). While the agents wait for you on this
   question: an extra button **"Save and tell the Planner"** with an optional note ("I edited the question by hand:
   answer check prt_ans1…", parity D14).
8. States: empty question ("This question has no content yet. Start with the question text."), section that can't be
   shown as a form ("This answer check can't be shown as a form: its text doesn't follow the expected layout. Edit it
   as text below." — parity D6 fallback), conflict with a newer draft ("A newer draft (#3) arrived while you were
   editing #2. Your changes are kept. [Load #3] [Compare]", parity D2).

### Flow 5. Save and export

1. **Save** (S10): toast or choice dialog; nothing before Save creates anything.
2. **Publish**: explicit, confirmed (NEEDS SERVICE for hand edits).
3. **Export** (S11): from a tab (Ctrl Shift E), from the explorer selection (bulk), or from the review "Download for
   Moodle". Done: file downloaded + "Open my Moodle import page ↗".
4. Errors: no permission / conflict / gitsync rename / question doesn't build / missing validation tag / network
   lost (S10, S11 copy).

### Flow 6. Uploads library

1. Upload (button or drop anywhere on the Uploads view, or drop onto the agent box which uploads and attaches).
2. Per-file status Uploading → Reading text → Indexing → Ready; the agent box can attach a file that is still
   indexing ("Indexing… the agents will wait for it").
3. Use: "@file exercise 3"; the Run log records what was read.
4. Delete; history; "Seen by".
5. Errors: no text, protected, too big, unsupported type ("We can read PDF, LaTeX, Markdown and plain text. Word files:
   save as PDF first."), indexing failed ("Indexing stopped partway. [Try again] [Delete]").
6. Empty: "No files yet. Upload a PDF, LaTeX or notes, then ask the agents for a question from them."

### Flow 7. Settings

S14. Keys: add (test on save), test ("✓ Worked just now" / error copy from S2), replace (old deleted only after the
new one passes), delete (names the agents affected). Models per agent with presets; "Applies from the agent's next
turn, also during a run". Language (interface vs questions). Default bank. Moodle import link. Keyboard. States:
saving ("Saved"), failed ("Couldn't save the setting; your previous choice is still in use. [Try again]").
Every settings change made during a run is logged into that run's own transcript (today's logging goes to the wrong
session, parity finding 3).

### Flow 8. Usage

S15. Per day / question / agent; BYOK estimate vs metered bill; limits with "warn" or "stop new runs" (a limit
never stops a run halfway: "You've reached your monthly limit. The current run will finish; new runs need you to
raise the limit."). Empty, counting, export CSV.

### Flow 9. Errors and edge states

All error banners follow one pattern: **what happened · what is safe · what to do (a button)**. Technical details
fold away under "Details" (the traceback, the engine's exact words).

| Situation | Where it shows | Copy | Way out |
|---|---|---|---|
| Key rejected mid-run | Dock, red card; run pill "Stopped: key problem" | "xAI refused the key for the Planner: it may be mistyped, expired or revoked. The run stopped; what was saved stays in its draft." | [Replace the key] [Switch the Planner to another model] [Start a new sitting] |
| Out of credit | same | "The xAI account behind your key is out of credit. Top it up on xAI's website, then carry on." | [Open xAI billing ↗] [Switch model] (metered: "You've used your plan's allowance. [Raise the limit]") |
| Rate limited | amber line in the build card, not an error yet | "The AI service is busy, so the agents are waiting a moment and trying again" (`ui/run_status.py` retry wording) | Stop stays available |
| STACK checker down | status bar "STACK checker unreachable"; preview and Check show it; a build pauses | "Our STACK checker isn't answering. The agents will wait and try again for a few minutes; your work is safe." | [Retry now] [Stop] — NEEDS SERVICE: today a build crashes on a connection error (`ui/run_status.py` describe_crash) |
| Bank save failed / no permission | toast + Problems | S10 copy | Download instead / compare / save as new draft |
| Run crashed | Dock red card | "Something went wrong inside the agents, and the run stopped. Everything saved before this stays in its draft." + Details | [Start a new sitting] [Report this] |
| Reply cut off | Dock | "An agent's reply grew too long and was cut off. Starting again usually works; if not, ask for a smaller change at a time." | [Start a new sitting] |
| Network lost mid-run | top-bar banner, grey | "You're offline. Your run keeps going on our server; we'll catch up when you're back." Editing continues locally; Save waits. | automatic; [Try now] |
| Back online | banner, green, 4 s | "Back online. 14 new steps while you were away." The dock replays missed lines from the last one seen (stream `seq`, `agents/event_stream.py:118-183`). | — |
| Page refreshed mid-run | normal workbench + dock | "Reconnected to your run on U07.02 (round 2 of 3)." | — NEEDS SERVICE: runs per user that outlive a page (D11; today a reload is a new session, `ui/tab_state.py:30-32`) |
| Two tabs | the second tab's dock | "This run is open in another tab. You can watch here; to type or press Continue here, [Take over]." Stop works from both. | Take over moves the input to this tab; the other tab shows "Watching — taken over in another tab". |
| Two tabs editing the same question | editor | "U09.08 is also being edited in another tab. Saves from both are kept as separate versions." | [Compare] |
| Navigation marker typed | invisible | a user's message that starts with the internal marker is sent as plain text, never parsed (parity finding 5) | — |

---

## 6. A typical build, minute by minute (illustrative, UNVERIFIED timings)

The question: U07.02-like plane question from the plan in S6. Steps and wording come from `ui/run_status.py`'s
tables; round limit 3 from `agents/authoring_loop.py:114`.

| Time | Run pill (top bar) | Dock | Main area | Bottom Run log |
|---|---|---|---|---|
| 0:00 | ● Planner is locking in the plan… [■ Stop] | You: "Yes, build it." · Planner thinking (live, open) | Plan tab | "Plan locked in" |
| 0:05 | ● Choosing reference pages (build round 1 of 3)… | Build card appears: Round 1 · ● Reference pages | Draft #1 tab opens: "Waiting for the draft…" | "Build round 1 of 3 starts" |
| 0:12 | ● Author is writing the draft (round 1 of 3)… | ✓ Reference pages chosen (3 sheet names) · Author thinking (live) streams, pinned to the newest line | — | "Retriever chose: …" |
| 1:20 | ● Putting the draft together (round 1 of 3)… | ✓ Author wrote the draft · ● Put together | Draft #1 fills in all at once (✎ marks on every section); preview builds | "Applying the Author's changes", "Putting the draft together" |
| 1:25 | ● Checking the draft with STACK (round 1 of 3)… | ● Check with STACK | Preview shows "Checking…" | "Checking with STACK" |
| 1:27 | ● STACK found a problem, so the Author is having another go… | Round 1 ✗ "STACK said: Error(s) in question-variables: … [Details]" · Round 2 starts | Draft #1 marked "didn't pass"; Problems shows STACK's words | the engine's exact message |
| 1:28–2:30 | ● Author is writing the draft (round 2 of 3)… | Author thinking (live) | Draft #2 tab ready to fill | — |
| 2:35 | ● The draft passed STACK's checks; the Planner is reviewing it… | Round 2 ✓ · Planner thinking (live) | Draft #2 preview interactive (the user can try answers while the Planner reviews) | "Check passed: 5 tests, 1 result to settle" |
| 3:05 | ● Waiting for you | Planner's review + decision card (S8); a soft chime off by default | Layout switches to **Review** only if the user hasn't moved since the build began (never yank a user who is working elsewhere; otherwise a "Review ready" badge on the dock tab) | — |
| 3:30 | ● Publishing… | You: "Approve. Test 4: that's what I want." · Planner records it | — | "Test 4's expectation set to the observed result", "Published" |
| 3:40 | ○ Idle | "✓ U07.02 published as version 1." [Download for Moodle] [Make another] | Tab badge turns green "v1 latest" | — |

**Thinking:** each agent's live thinking streams in the dock in a fixed-height box (about 8 lines), auto-scrolling
unless the user scrolls up ("↓ Jump to newest" appears), capped at the last 20,000 characters as today
(`ui/chat_panel.py:120-170`); when the agent finishes, the box folds to "▸ Author thought for 1 min 8 s" with the
full text one click away. **Stop** is in the top bar the whole time. **Continue** appears only at a pause, as the
build card's primary button and Ctrl Shift Enter. The user can open other questions, preview, even edit other
questions by hand during the whole build; only the question being built is read-only.

---

## 7. Components (design-system seed) and visual tone

### Components

Shell and navigation
- App shell (top bar, activity rail, status bar), Bank switcher, Command palette, Quick-open, Tabs (with dirty
  dot, badge, close, overflow menu), Split pane with draggable divider, Layout switcher, Drawer (tablet), Bottom
  sheet (tablet), Bottom panel with tabs.

Run and agents
- **Run pill** (idle / thinking / working / waiting for you / stopping / stopped / crashed / offline) with **Stop
  button**; Agent message (monogram avatar C P A R, name, text, timestamp); **Thinking block** (live, folded,
  hidden-with-line); Status line (muted, one line, icon); Hand-over line; **Build card** (rounds, steps with
  ✓ ● ○ ✗, elapsed); **Decision card** (verdict rows, four decisions, disabled-with-reason); Plan card (versioned);
  "Looking at" chip; Attachment chip (@file); Message box with agent picker; Model/effort popover.

Question editing
- Collapsible section (title, summary, status, actions); Code field (syntax colours for `[[…]]`, `{@…@}`, LaTeX,
  HTML; line numbers; fold); Language toggle EN│IT inside a field; Key-value form row (label, value, default hint,
  remove); **PRT check row** (collapsed one-liner / open full form); **True/False outcome pair**; **PRT tree graph**
  (nodes, T solid / F dashed edges, stop scores, hatched unreachable node, focus ring on the edited node);
  Question-test row (✓ / ✗ / ? with expected vs got); Problems chip and list; Undo / Back-to-last-save buttons.

Preview
- Preview frame (MathJax, STACK inputs, iframes for JSXGraph/Parsons); Variant picker; Language picker; Version
  badge (green latest / orange not latest / blue draft / violet unsaved); Verdict label (Correct / Partially correct /
  Incorrect + score); Technical information disclosure.

Data views
- Explorer tree, Explorer table with multi-select and bulk bar, Version timeline (lanes), **Section diff** (field-level
  with raw-XML toggle), Uploads table with per-file status, Usage bar chart (single colour) and breakdown tables.

Feedback
- Toast (with Undo), Inline banner (info / warning / error, always with an action), Confirm dialog (only for
  destructive or leaving actions), Empty state (one sentence + one button), Skeleton rows, Progress bar (uploads),
  Spinner (≤ 1 s waits only; longer waits say what is happening).

### Visual tone

- **Professional but not too serious:** quiet greys, one confident accent, warm plain words, no mascots, no emoji in
  product chrome (today's 🧭🗂️✍️ avatars become letter monograms; emoji may still appear in user content).
- **Colour.** Ink `#1D232B` on paper `#FBFAF7` (light), paper `#15181C` / ink `#E6E4DF` (dark). **Accent: deep teal
  `#0F6E6E`** for the one primary action and focus. Semantic: true/pass green `#2E7D4F`, false/fail red `#B3261E`,
  warning amber `#9A6700`, draft blue `#2F5FB3`, unsaved violet `#6E4BB5` (keeps today's badge meanings). All text
  pairs to be checked at 4.5:1 and UI edges at 3:1 before use (values are proposals, contrast **not yet measured**).
- **Type.** UI: Inter (or IBM Plex Sans), 13 px compact / 14 px comfortable, 1.45 line height; code: JetBrains Mono
  (or IBM Plex Mono) 12.5/13 px; maths: MathJax output as in Moodle. Headings sparing: pane titles 12 px small caps
  with letter-spacing, question titles 15 px semibold.
- **Density.** Compact (default for "Show me everything"): 28 px rows, 8 px gutters. Comfortable (default for new
  users): 34 px rows, 12 px gutters. 4 px spacing grid. Borders 1 px hairlines rather than cards-with-shadows; panes are
  separated by space and a hairline, not boxes.
- **Motion.** 120 ms fades for panes and the preview crossfade; none for streaming text; all off under
  `prefers-reduced-motion`.

---

## 8. Accessibility (WCAG 2.1 AA)

- **Keyboard (2.1.1, 2.1.2, 2.4.3):** every action reachable without a mouse; the palette is the universal fallback.
  F6 / Shift F6 cycles regions (top bar → rail → explorer → editor panes → dock → bottom panel → status bar). Roving
  tabindex in the explorer tree, tab strip, PRT check list and tree graph (arrow keys move between checks along T/F
  edges; Enter opens the check). No keyboard trap in code fields: Esc then Tab leaves (stated in the field's help).
  Single-key shortcuts only outside text fields and re-bindable (2.1.4).
- **Focus (2.4.7):** 2 px accent ring with 2 px offset on every focusable element, never removed; focus moves to the
  dialog on open and back to the trigger on close; after Stop, focus goes to the run status message.
- **Live regions (4.1.3):** the activity line is `role="status"` (polite) and announces **only when the step
  changes** ("Checking the draft with STACK"), never per token. Streaming thinking and streaming replies are **not**
  live regions (`aria-live="off"`), with a "Read latest" button and a setting "Announce when an agent finishes
  speaking" (default on: "Planner replied" + first sentence). Errors that stop a run use `role="alert"`. Decision
  needed: polite announcement "The Planner is waiting for your decision".
- **The PRT tree graph is a duplicate, not the only source:** the check list is the accessible primary; the graph has
  `role="img"` with a generated text alternative ("Check 1: ans1 equals ta1. True: score 1, stop. False: go to Check
  2. …") and a "Describe this tree" button. T/F are shown by label and line style, not only colour (1.4.1).
- **Contrast (1.4.3, 1.4.11):** body text ≥ 4.5:1, large text and UI edges ≥ 3:1, both themes; the badge colours get
  text labels ("Latest", "Not the latest"). Diff colours paired with + / − markers.
- **Reflow and zoom (1.4.4, 1.4.10):** 200 % zoom keeps everything usable by collapsing to the tablet layout; no
  horizontal scrolling except inside code fields and the diff.
- **Language (3.1.2):** preview text in a `[[lang code='it']]` block is rendered with `lang="it"` so screen readers
  switch voice. **UNVERIFIED** that STACK's render output lets the proxy mark this reliably.
- **Maths:** MathJax's assistive MathML on. STACK's own input widgets (matrix grid, Parsons drag-and-drop) are STACK's
  accessibility, **UNVERIFIED** here; Parsons blocks support double-click (STACK's own copy says so) but keyboard
  ordering inside the sandboxed iframe is not ours to fix.
- **Names and labels (1.3.1, 4.1.2):** icon buttons have text labels (visible with "Show labels", always as accessible
  names); the run pill's Stop is "Stop the run". Iframes titled ("Question preview: U07.02").
- **Timing (2.2.1):** nothing the user must do times out; a pause waits indefinitely; offline keeps edits.
- **Pointer:** targets ≥ 24 × 24 px even in compact density (2.5.8 is a 2.2 criterion, adopted anyway).

---

## 9. What this concept is deliberately bad at

- **The occasional teacher who wants one question, once.** Even with the Start tab and hidden panes, the screen's
  bones are an IDE: tabs, panes, a palette. A guided wizard would get that person to a finished question with fewer
  decisions. The concept accepts a steeper second hour in exchange for a fast thousandth one.
- **Phones.** Below 600 px it offers only preview and run monitoring with Stop. Editing a 5-check PRT next to its tree
  and preview does not fit a phone, and the concept doesn't pretend.
- **Discoverability without the keyboard.** Many capabilities live in the palette and context menus. Mouse-only users
  find them through the rail and "⋯" menus, but slower.
- **Screen-reader users get a heavy page.** Many regions and splits are navigable (§8) but a linear wizard would be
  simpler to hear. The concept compensates with landmarks and the palette, not by being simple.
- **Real-time co-editing.** Two people on one question get versions and a compare view, not live cursors. A bank is a
  repository, and the concept leans on its history rather than inventing a second sync model.
- **Translation of the interface.** Dense labels, abbreviations in narrow columns ("Checks 5 (7)") and shortcut hints
  are harder to translate well than full sentences.
- **Support and onboarding cost.** Layouts, splits, presets and technical-names mode multiply the states support has
  to understand ("my tree vanished" = a closed pane).
- **It shows more of the machinery.** Per-agent model and effort controls, Run log, test verdicts: experts love them,
  but they invite tinkering that raises cost and makes runs harder to compare. Presets are the counterweight.
- **It depends on today's agent shape.** The build card's steps (Retriever → Author → assemble → STACK → Planner
  review) mirror the current pipeline; if the topology changes, the card changes with it.

---

## 10. Problems with decided items, and what the service lacks for this concept

Flags (decisions or risks, for Michele):

- **F1. "A pause between build rounds" is not today's behaviour.** The pipeline pauses only when the Planner has just
  changed an agent setting (`agents/planned_authoring.py:615-690`); Michele removed the unconditional pause on
  2026-07-19 as needless friction. This concept keeps today's pause and adds **"Pause after each round" as an opt-in,
  default off**; turning it on is a new service behaviour.
- **F2. Stop "always available" needs the service too.** The concept puts Stop in the top bar, but the service has no
  "end this sitting" while the run waits for the user (parity finding 2, gap 6), and Stop waits for an in-flight STACK
  check or git step (`agents/app_service.py:210`).
- **F3. The recommended settings need two providers' keys** (Grok 4.6 for three agents, Claude Haiku 4.5 for the
  Retriever, `agents/agent_settings.py:225-236`). A new BYOK user with one key would see the Retriever fail. Presets
  must be computed from the keys the user has. And per-user keys exist only for Anthropic today
  (`agents/session.py:108-112`; others from the server environment, `agents/backend_router.py:75-83`), so BYOK for
  xAI, DeepSeek or OpenRouter is not possible yet. **Model-agnostic risk** if the product ships with only the
  Anthropic path per user.
- **F4. Publishing a hand edit has no service call.** Merge happens via the Planner's APPROVE or the agents' merge tool;
  the concept's "Publish…" button needs one (and a decision: does a direct publish skip the Planner's review on
  purpose?).
- **F5. Bulk actions multiply drafts.** Tagging 6 questions = 6 saves = today 6 branches and 6 PRs (one per question,
  `agents/human_edit.py:348-372`). The concept warns ("This saves a new version of each of the 6 questions") but a
  single batch draft would need a service change. Bulk download and bulk STACK check create nothing and are safe.
- **F6. Decision buttons vs. the Planner's tool.** The decision card sends plain words that the Planner turns into
  `submit_review_decision`; that works today but can be misread. A direct structured call is faster and safer but
  creates a second path to the same decision, which the current design ("a decision exists only through that call",
  `agents/planner.py:586-590`) avoids. Needs Michele's call. If buttons send text, they must also be escaped against
  the navigation marker (parity finding 5).
- **F7. Key display.** D8 says keys are never sent back to the browser. The concept shows no fragment at all (not even
  the last 4 characters, which many products show). Confirm that's the intent; it makes "which key is this?" harder
  for users with several.
- **F8. Uploads (D9) are entirely unbuilt** (no upload, indexing or retrieval code in `agents/`). The "Seen by"
  provenance needs agents to log which passages they used. Uploading means sending the user's material to the model
  provider: needs a rights and privacy notice (the Ghana transcription was partly declined on copyright, memory notes).
- **F9. Two tabs and refresh survival** (D11) contradict today's "each tab is its own session"
  (`ui/tab_state.py:12-36`): the concept treats a run as belonging to the user, watchable from several tabs with one
  "driver". That is a change of model, not just plumbing.
- **F10. Live-filling fields during a build** needs the Author's output streamed in sections; today the draft arrives
  whole. The concept's fallback (draft appears at once, changed sections marked) works with today's events.
- **F11. STACK checker down mid-build** crashes the run today (connection error → crash text). The concept asks for a
  wait-and-retry instead.
- **F12. Repo-agnostic wording.** All bank copy says "a repository on GitHub (or Forgejo)"; the glossary must not say
  "a GitHub repository" as today's does (`ui/app.py:302`). The "Copy the bank to your account" (fork) action is
  GitHub/Forgejo-shaped; any host behind the repo-host interface needs an equivalent or the button hides.
- **F13. No running cost** is respected (Usage only, after the fact). Note the tension: an expert workspace would
  normally show a live meter; this concept deliberately does not.
- **Not verified:** all timings in §6; colour contrast of the proposed palette; accessibility of STACK's own widgets;
  whether `lang` attributes can be set on rendered `[[lang]]` blocks; illustrative content flagged in each screen
  (sample answer in S5, observation on test 4 in S8, draft names, filenames, usage figures).
