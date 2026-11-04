# UI synthesis: the chosen concept for the STACK web app

The brief for a clickable mockup. It picks one of the three concepts, grafts the best ideas of the other two
onto it, resolves the conflicts between them, and specifies every screen, flow, state and word.

Written 2026-10-03, read-only. Inputs: `concept_teacher_first.md`, `concept_conversation_centre.md`,
`concept_expert_workspace.md`, `ground_parity.md`, `ground_content.md`, `ground_single_user.md` (all in this
folder) and the three judges' scores. Repo paths are relative to `C:/Users/ACER/stack-agents-michele`.

Conventions:
- **UNVERIFIED** = not checked. **ESTIMATE** = reasoned, not measured. **ILLUSTRATIVE** = example values that
  show a screen's shape, not data from a real run. **NEEDS SERVICE** = the UI needs something the service
  (`agents/app_service.py` and below) does not do today; section 6.2 collects them.
- Code claims marked "(checked)" were re-read for this document. Other `file:line` citations are carried from
  `ground_parity.md` or the concepts, which cite them.
- Sample content is the real reference questions P1 (`on-demand/quadratic_factoring.xml`), P2 (`U07.02`) and
  P3 (`U09.08`) quoted in `ground_content.md` §1.5. House rules are shown even where the reference copies
  differ: **penalty 0**, follow-through scores **1** (`ground_content.md` §1.4).
- `[App]` stands for the product name (none yet). No emoji in product chrome; symbols in wireframes (✓ ● ○ ✗ ■ ▸)
  stand for icons.

---

## 0. Key points first

1. **Winner: teacher_first** (105 points) over conversation_centre (103) and expert_workspace (93). Two of three
   judges ranked it first; the third ranked expert_workspace first but recommended teacher_first's shell and
   editor. No override. The margin over conversation_centre is narrow; the deciding criterion is the one the
   paying market turns on, a newcomer's first question (26 vs 22 vs 11).
2. **The shape:** one question, one road (*Plan → Build → Review → In your bank → Downloaded*); two places
   (*Questions*, *Materials*); an **assistant panel** beside whatever question you look at; one primary button per
   view, always the next step on the road.
3. **From conversation_centre:** the assistant panel is a typed list of **cards projected from the event stream**
   (plan, build, review, your edit, receipt, error, safety); the **build card pinned above the composer**; Stop in
   three places that act as one control, with **Send turning into Stop**; starter chips that fill and never send;
   Ctrl+Enter to send; the "Looking at" chip with ×; the plan card's **"Answers we'll test"** row; receipts driven
   by the recorded decision, never by the click; a **safety card** before any agent action that changes the bank.
4. **From expert_workspace:** a **"What changed"** section diff between drafts and an always-available question-test
   list in the review; an **Activity** log (timestamped steps, reference sheets chosen, files read); a model and
   effort popover in the assistant header; **"Show technical names"**; non-creating **bulk actions** (download,
   test with STACK); **Versions & compare**; pre-download checks (missing `[[validation:x]]`, doesn't build); a
   single **driver tab** with "Take over"; never yanking the layout when a review arrives; Ctrl+K.
5. **The winner's judged fatal flaws are all addressed** (table in 1.6): the unknowable "In Moodle" step becomes
   "Downloaded"; the fixed "2 to 4 minutes" becomes elapsed time; Stop stays visible while waiting (as **End**);
   the two-tab race gets a driver lock; experts get diff, Activity and model control. One depends on a decision
   only Michele can make: **how a review button reaches the Planner** (open question Q1, recommendation:
   a server-validated structured decision).
6. **Moodle's words are kept in the editor** ("Potential response tree", "Node", "Question tests", "Input"), each
   with a one-line plain hint. expert_workspace's renaming of nodes to "Check" is rejected. The word "check" is
   reduced to one meaning: Moodle's student **Check** button.
7. **The editor gains what all three lacked**: Specific feedback, Options, Multiple tries (Penalty 0) and a
   read-only Deployed variants list (judge 2). Specific feedback and Options sit outside today's fields view:
   NEEDS SERVICE.
8. **Rejected:** the IDE shell (tabs, splits, saved layouts), Source view and per-section "Show as text" (Michele
   2026-09-30: no such switch), live-filling fields, opt-in pause after every round, bulk tagging (it would open
   one draft per question), "What I checked ✓" ticks that dress the Planner's words as checks.
9. **The service work this design needs** is listed in 6.2 (16 items). The biggest: per-provider BYOK, a run
   registry per user (refresh survival, tabs), a human "Add to bank", a structured review decision, a direct
   Planner entry, a reply that refuses to queue blind, and the STACK proxy (D10).
10. **Biggest product risk, not reopened:** D7 makes GitHub the only door. A teacher with no GitHub account and
    no API key faces two walls before the first question. The design lowers them (sample bank, key help,
    metered option) but cannot remove them.

---

## 1. The decision

### 1.1 Scores

Per judge (sum of the five criteria, each out of 10):

| Concept | Judge 1 | Judge 2 | Judge 3 | **Total** | Judges' ranks |
|---|---|---|---|---|---|
| **teacher_first** | 34 | 34 | 37 | **105** | 1st, 2nd, 1st |
| conversation_centre | 36 | 31 | 36 | **103** | 2nd, 3rd, 2nd |
| expert_workspace | 30 | 32 | 31 | **93** | 3rd, 1st, 3rd |

Per criterion (sum over the three judges, out of 30):

| Criterion | teacher_first | conversation_centre | expert_workspace |
|---|---|---|---|
| Newcomer's first question | **26** | 22 | 11 |
| Expert power | 12 | 14 | **26** |
| Agent progress and Stop | 23 | **26** | 23 |
| Error handling | **23** | 21 | 21 |
| Consistency, accessibility, feasibility | **21** | 20 | 12 |
| **Total** | **105** | 103 | 93 |

An honest note: judge 1 gave conversation_centre a higher raw total (36 vs 34) but still ranked teacher_first
first, on the newcomer criterion.

### 1.2 Why teacher_first, and why no override

- **It wins where the market is.** The paying users are teachers worldwide, most of whom will write a question
  occasionally. teacher_first scores 26/30 on the newcomer's first question; conversation_centre 22,
  expert_workspace 11. All three judges place expert_workspace last for newcomers.
- **Its weaknesses are graftable; the others' are structural.** teacher_first's lowest score is expert power
  (12/30): diff, run log, model control, bulk download and technical names all bolt on without changing the
  shell. conversation_centre's fatal flaw (judges 1, 2, 3) is that the question lives in a 560-760 px side panel
  next to a chat, which no graft fixes without becoming teacher_first. expert_workspace's (judges 1, 2, 3) is the
  IDE shell itself.
- **It fits the service and accessibility best.** Page routes with deep links, a review that maps one-to-one onto
  the Planner's `qtest_verdicts` (APPROVE needs every verdict "intended", `agents/planner.py:862-875`, checked),
  and an editor that reflows to 320 CSS px with the node table scrolling in its own box (judge 3: the only one of
  the three that meets WCAG SC 1.4.10).
- **Override considered and declined:** conversation_centre is 2 points behind and has the best progress design.
  That design is grafted whole (1.3), so choosing conversation_centre's shell would lose teacher_first's road,
  review checklist and full-page editor to gain nothing the graft does not already bring.

### 1.3 Grafts from conversation_centre (runner-up)

| # | Graft | Where it came from | Why | Fixes |
|---|---|---|---|---|
| C1 | **The assistant panel is a typed list of cards projected from the event stream**: message, thinking, handoff line, status line, plan, build, pause, review, your edit, receipt, error, safety, end. Each card kind maps to event kinds (table in 2.3). | CC §2 thread vocabulary | Judge 3: "a 1:1 map onto EventStream (seq, events_after, live_version)"; one reducer over replayed events; reconnect = replay from the last `seq`. The Activity log, run pill and road bar are views of the same data. | Feasibility; refresh catch-up (with the run registry) |
| C2 | **Build card pinned above the composer** while it runs: a checklist that fills in, live thinking only in the current row, steps under 400 ms shown as already done, STACK's error quoted exactly, elapsed time in the header. | CC S7, §5 | Highest-scored progress design (26/30). | TF's "Usually 2 to 4 minutes" stated as fact (judges 1, 3) |
| C3 | **Stop is one control in three places**: top-bar run pill, build card header, and the composer's Send button, which becomes Stop while anything runs. Ctrl+. anywhere. Esc never stops. No confirmation. | CC S7, §5, §7 | Stop sits where the hand already is. | Strengthens the standing rule |
| C4 | **"Build 2" vs "Attempt 2 of 3"** named apart: Build = the outer plan-build-review round (no cap, `agents/planned_authoring.py:1225`, checked); Attempt = the Author-STACK loop (cap 3, `agents/authoring_loop.py:114`, checked). | CC S7 | One counter for each thing. | TF's two unexplained counters (judge 1) |
| C5 | **Starter chips fill the box and never send; Ctrl+Enter sends; Enter is a newline**; "Nothing is charged until you send" under every composer. | CC S3, §7 | Makes "nothing is billed until you act" true by construction (judges 1, 3). | — |
| C6 | **Plan card row "Answers we'll test"** listing the question tests the plan intends ("the factors in the other order: full marks; the expanded expression: no marks"). | CC S6 | The review's "the test expected none" then points back to something the teacher approved. | TF's unexplained "The test said" (judge 1) |
| C7 | **Receipt cards driven by the decision the Planner recorded**, not by the click ("Added to your bank as version 1"). | CC S8 | A misread button can never show a false "Added". | Partial guard for Q1 |
| C8 | **Your-edit card** after a hand save while a conversation is open, with **Tell the Planner now**. Replaces the dev UI's "Save & tell Planner" and "Save & start Planner" (parity D14, D15). | CC flow 4 | Save verbs drop from four to two (**Save draft**, **Add to bank**). Also removes the TODO.md:25-26 bugs by design. | — |
| C9 | **Safety card** before any agent action that changes the bank's main copy or deletes: "The Concierge wants to delete *U3.08* from your bank. [Delete it] [Don't]". NEEDS SERVICE: a code gate. | CC flow 6 | Uploaded files (D9) are a prompt-injection path to tools that write, delete and merge on main with only a prompt guard (`ground_single_user.md` B8). | TF F10's unbacked promise |
| C10 | **"Looking at" chip** on the composer, removable with ×: exactly what selection travels with the next message. | CC §0, EW S6 | Makes the invisible selection note (`agents/app_service.py:513-526`) visible and controllable; protects "looking is never asking". | — |
| C11 | **"Save when the Planner is done"** as the Save button's disabled label instead of a silent refusal. | CC flow 5 | Honest about `save_blocked` (`agents/app_service.py:536-562`, checked). | EW's undesigned save state (judge 3) |
| C12 | **Error card shape**: one sentence, what is safe, one way out, folded Technical details; plus a "Jump to what needs you" shortcut (Alt+J). | CC flow 9, §7 | Old errors do not scroll away unseen: the pill points to them and Alt+J jumps. | — |

### 1.4 Grafts from expert_workspace (third)

| # | Graft | Where it came from | Why | Fixes |
|---|---|---|---|---|
| E1 | **Review tabs "What changed" and "Question tests"** beside "Try it": a per-section diff from the previous draft (or from the bank's current version), and every question test with expected vs actual mark and the node it reached. The tests tab is not open by default (standing rule: qtests collapsed). | EW S8 | Judge 2: "the only way an expert can trust an agent's draft without re-reading every section"; the data comes from STACK, not from the Planner's account of itself. | TF has no audit (judge 2 fatal flaw) |
| E2 | **Activity tab** in the assistant panel: timestamped steps, which reference sheets the Retriever chose, STACK's exact words, which pages of which material each agent read. | EW S7 Run log | Audit trail without noise in the conversation; the natural home for D9's "which agent saw which file". | TF has no run log (judge 2) |
| E3 | **Model and effort popover in the assistant header**: "Planner · Grok 4.6 · medium ▾", per agent, "applies from its next turn". | EW S6 | Experts steer without leaving the question; newcomers never open it. | TF's "two clicks deep" (judges 1, 2) |
| E4 | **"Show technical names"** (Settings → Workspace, off by default): branch, commit and PR in small grey monospace beside the plain words; raw node labels (`prt_ans1-3-T`). | EW §2 | One UI for both audiences without forking copy (judges 1, 3). | TF's hidden git (its F6) |
| E5 | **Bulk bar on the Questions list, limited to actions that create nothing**: Download for Moodle, Test with STACK. | EW S5, F5 | Michele's review rounds need it; neither action opens a draft. | TF's "no bulk" (judges 1, 2, 3) |
| E6 | **Versions & compare**: a version history per question; pick two, see a section diff in Moodle's terms ("Potential response tree prt_ans2 › Node 2 › If true › Score: 0.5 → 1"), with the raw XML difference one toggle away (read-only). | EW S10 | Field-level history is an everyday expert need. | TF's "no compare" |
| E7 | **Checks before download**: a missing `[[validation:x]]` tag ("Moodle refuses such a question; the engine we use does not catch it") with [Add it for me]; a question that doesn't build. | EW S11 | A known real failure (memory reference: Moodle import rejects it, the STACK-API does not). | — |
| E8 | **One driver tab per run**: other tabs watch; "Take over" moves typing and Continue; Stop works from every tab. NEEDS SERVICE: `reply()` must refuse to queue when no prompt is open. | EW flow 9 | `AgentRun.reply()` queues blind (`agents/app_service.py:266-278`, checked), unlike `send_navigation()` which checks `awaiting` (`:285-297`, checked); a second tab's reply could be eaten by the next prompt, the build pause included. | TF's and CC's two-tab race (judge 3 fatal flaw) |
| E9 | **Never yank the layout**: the review view opens by itself only if the user hasn't moved since the build began; otherwise a "Review ready" badge on the run pill and a polite announcement. | EW §6 | Respects someone working elsewhere; resolves judge 3's worry about TF moving focus. | — |
| E10 | **Command palette (Ctrl+K)** as an optional layer: questions, materials, actions, settings by name. | EW S13 | Expert speed at no cost to newcomers (judge 1). | — |
| E11 | **Problems list with "Go to" links** under the editor's build chip ("Node 4 → Next points to node 7, which doesn't exist. [Go to node 4]"). | EW S9 | A header chip naming one line is not enough for a broken PRT (judge 2). | TF's single-chip feedback |
| E12 | **Replace a key: the old one is deleted only after the new one passes its test.** | EW flow 7, CC flow 7 | Nobody locks themselves out. | — |

### 1.5 Fixes to the winner that are not grafts

| Fix | Judged problem it answers |
|---|---|
| Road step "In Moodle" renamed **"Downloaded"** with the tooltip "We can't see your Moodle. This only says you downloaded this version." | Unknowable state (judges 1, 3) |
| While the run waits for you, the pill keeps the same red-outline button, labelled **End**: "End this conversation. Your draft stays." It calls the same `AgentRun.stop()`, which already wakes a waiting run (`agents/app_service.py:255-264`, checked). | "Stop always available" broken while waiting (judges 1, 3) |
| No duration promises. Elapsed time is shown; after 3 minutes in one step a calm line appears: "Still writing. Long questions can take several minutes; you can stop at any time." | ESTIMATE shown as fact (judges 1, 3) |
| Setup copy rewritten so "repository", "access on GitHub" and "with that name already exists" leave the main path ("A bank called *stack-questions* already exists in your GitHub space. [Use it] [Choose another name]"). | GitHub words on a normal screen (judge 1) |
| Editor keeps Moodle's "Question tests" label (TF had renamed it "Test answers"). | Moodle-mirror rule (judge 2) |
| Review cards are titled **"Marks to confirm"**, the editor button is **"Run question tests"**, the engine is **"STACK"**: "check" means only Moodle's student button. | "check" overloaded (judge 1, about EW) |
| A gitsync bank is detected by its `top/` folder and then **confirmed by the teacher**, never assumed. | Wrong-folder trap (CLAUDE.md; TF F13) |
| The Planner's review is shown as the Planner's words, attributed; only facts STACK produced get ticks, labelled "from STACK". | Trust (judge 2 on CC; applied here too) |

### 1.6 The winner's judge-identified fatal flaws, and what happened to each

| Fatal flaw (judge) | Status | By |
|---|---|---|
| "In Moodle" road step cannot be known (1, 3) | **Fixed** | 1.5 rename |
| Review checklist depends on an undecided structured decision (1, also 2 "all three") | **Mitigated; decision needed** | C7 receipts; Q1 recommends a server-validated decision endpoint. The mockup draws the checklist; the build must not start before Q1 is answered. |
| No audit of the agents: no diff, no run log, model hidden (2) | **Fixed** | E1, E2, E3 |
| Two-tab race; Stop missing while waiting; "2 to 4 minutes" as fact; expert dead end (3) | **Fixed** (race: NEEDS SERVICE) | E8; 1.5; C2; E1-E6, E10 |
| GitHub as the only door (all) | **Open risk, D7 not reopened** | Lowered by the sample bank, the key-help link, the metered option; flagged in 6.1 |
| BYOK not model-agnostic below the service (all) | **Open, NEEDS SERVICE** | Presets computed from the keys held; flagged in 6.1 |
| No Specific feedback, Options, deployed variants (2, all) | **Fixed in the design; NEEDS SERVICE** | Editor sections in 2.7 |

### 1.7 Conflicts between the concepts, resolved

| Conflict | Options on the table | Chosen | Why |
|---|---|---|---|
| Shell | TF pages + side assistant / CC thread at the centre / EW IDE | **TF pages + side assistant** | 1.2. |
| Save verbs | TF "Save" + "Add to bank" / CC "Save draft" + "Put in the bank" / EW "Save version" + "Publish" | **"Save draft" + "Add to bank"** | "Save" alone suggests the bank changes; "Add to bank" is shorter than "Put in the bank"; "Publish" suggests students see it. |
| PRT and node names | TF Moodle labels + hints / CC "Response tree" / EW "Answer check", "Check n" | **Moodle's labels + one-line hints** | Standing rule: the editor mirrors Moodle's form. |
| Question tests | TF "Test answers" / CC, EW "Question tests" | **"Question tests"** (hint: "answers STACK tries every time, with the mark each should get") | Moodle's word. |
| Uploads | TF "Materials" / CC "Library" / EW "Uploads" | **"Materials"** | "Library" reads as a question library next to "bank" (judge 1). |
| Random numbers | TF "Example 2 of 5" / CC "Variant" / Moodle "Question variant" | **"Variant 2 of 5"** with hint "each variant has its own random numbers" | Moodle's word, which teachers meet when they deploy. "Version" is kept strictly for saved history. Q5. |
| Concierge's place | TF hidden in the new-question thread / CC "To:" chip / EW dock with switch | **The Concierge is the bank's assistant** (Questions page); the **Planner is the question's assistant** (question page). The switch is in the panel's ⋯ menu. | Each agent appears where its job is; no "To:" chip to learn. |
| Where the review decision sits | TF right panel / CC thread card / EW dock card | **Right panel**, beside the draft | Try and decide in one view. |
| Qtests during review | EW "expanded for review" / TF only mismatches as cards | **Cards for decisions only; all tests behind a tab** | Standing rule: qtests collapsed unless expanded. |
| Stop shortcut | TF Alt+. / CC, EW Ctrl+. | **Ctrl+. (Cmd+. on Mac)** | 2 of 3; collisions UNVERIFIED (6.3). |
| Pause between rounds | Today's settings-change pause / EW opt-in every round | **Today's pause only** | Michele removed the unconditional pause 2026-07-19 (EW F1); an opt-in needs service work for little gain. |
| Editing during a build | EW: edit and save other questions / TF, CC: read-only the built one | **Edit anything except the question being built; Save waits with "Save when the Planner is done"** | `save_blocked` refuses every save while the sitting works (checked). A per-question lock is Q11. |
| Focus when the review arrives | TF moves focus / CC never steals / EW only if the user hasn't moved | **EW's rule** | Considerate, and accessible. |
| Raw XML | EW editable Source view / CC per-section "Show as text" / TF none | **Read-only raw diff in Compare only** | Michele 2026-09-30: no "Show as text" switch (parity D6). The fallback for a PRT the form can't show stays (parity D6). |
| Setup | TF stepper pages / CC checklist in an empty thread / EW one collapsible screen | **TF stepper**, with a sample bank and key help | Highest newcomer scores. |
| Density | TF comfortable / EW compact default for experts | **Comfortable by default; "Compact" in Settings → Workspace** | Newcomers first; one switch for experts. |

### 1.8 Rejected, and why

| Rejected | From | Reason |
|---|---|---|
| IDE shell: tabs, split panes, four saved layouts, bottom panel, status bar | EW | Judges 1-3: worst for newcomers, largest build, many states for support ("my tree vanished" = a closed pane). |
| Source view (editable XML) and per-section "Show as text" | EW, CC | Michele 2026-09-30 (parity D6); EW's round-trip is NEEDS SERVICE. |
| Live-filling fields while the Author writes | EW | Today a draft arrives whole at `draft_ready` (parity E1); NEEDS SERVICE for little teacher value. |
| "Pause after each round" opt-in | EW | Reverses a 2026-07-19 decision; adds a confirmation loop (memory: reduce confirmation loops). |
| Bulk tagging, bulk edits | EW | Each save opens a draft per question (EW F5). |
| "What I checked ✓" ticks for the Planner's review | CC | Judge 2: the Planner's claims styled as deterministic checks invite false trust. |
| Question on a 560-760 px side panel; "editor needs a larger screen" below tablet | CC | Judges 1-3; the second fails SC 1.4.10. |
| Keyboard defaults on browser keys (Alt+F, Ctrl+J, Ctrl+D, Ctrl+P, F6) | EW | Judge 3: collide with browser menus, downloads, bookmarks, print. |
| "Two tabs: either can reply" | TF, CC | Reply race (E8). |
| "Usually 2 to 4 minutes" | TF | 1.5. |
| A separate Library page plus Shelf plus Table vocabulary | CC | Five nouns for places (judge 1); this design has two places and one panel. |
| Read-only preview only below 600 px | EW | Fails SC 1.4.10 at 400 % zoom (judge 3). This design reflows; only phones are out of scope. |

---
## 2. The final concept

### 2.1 In one paragraph, and against the design bar

You describe the question you want in your own words. The assistant asks what is unclear, shows a plan written
as *what students see, what changes between students, how answers are marked, what they're told, answers we'll
test*, and builds it when you say so. You watch a checklist fill in, with the agents' thinking live in one place
and a Stop that is always under your hand. When it is done you try the draft as a student, confirm the marks STACK
gave to the test answers, and press **Add to bank**. Then **Download for Moodle**, with a button to your own
Moodle import page. Experts get the same road with more handles: a diff of what changed, every question test with
its result, an Activity log, per-agent models one click away, versions and compare, bulk download, technical
names on request, a command palette, and the full Moodle-shaped editor.

| Design bar | How this design meets it |
|---|---|
| Very intuitive for a newcomer | One road, one primary button per view, two places, plain words with Moodle's terms explained once, a sample bank, a key-help link, nothing billed until Send. |
| Very capable for an expert | Moodle-faithful full-page editor with node table and tree; What changed + Question tests in review; Activity log; model popover; Versions & compare; bulk download and test; technical names; Ctrl+K. |
| Slick | Pinned build card that fills in calmly (no flashing rows), crossfading preview, one accent colour, hairline borders, no modal unless something is destroyed. |
| Professional but not too serious | Warm paper background, deep teal accent, humanist sans, second-person copy, small agent monograms, no mascots, no exclamation marks in errors. |
| Genuinely useful | It catches the costly STACK failures before a student does: a correct answer marked wrong (the teacher's-answer warning, marks to confirm), a missing validation tag, compact XML. |

### 2.2 Navigation model

**Always on screen (desktop, ≥ 1200 px):**

```
+-------------------------------------------------------------------------------------------------------------------+
| [◇ App]  Linear algebra ▾   Questions   Materials        [ + New question ]   ( run pill, only when relevant )  ?  (M) |
+-------------------------------------------------------------------------------------------------------------------+
```

- **Bank switcher**: which bank you are in. A plain name until there is a second bank; then a menu with "Manage banks".
- **Questions / Materials**: the only two places.
- **+ New question**: always here, always these words.
- **Run pill** (one component, five states; full spec in 2.6):
  - hidden: nothing running and no conversation waiting;
  - working: `● Writing the draft · attempt 2 of 3 · 1:42   [■ Stop]`;
  - waiting for you: `● Waiting for you · Factorise a monic quadratic   [■ End]`;
  - stopping: `◌ Stopping…` (after 10 s: `◌ Still stopping: finishing a save to your bank`);
  - needs you after an error: `● Stopped: see the conversation` (red dot, click jumps there).
  Clicking the pill's text opens the question the run is about.
- **?**: Help drawer: "Words used here" (section 4), "Keyboard", "Show me around again", "Contact support".
- **(M)** avatar menu: Settings, Usage, Banks, Sign out.

**Routes (every view has a URL; a refresh lands on the same view):**

| Route | View |
|---|---|
| `/welcome`, `/setup/bank`, `/setup/ai`, `/setup/ready` | S1-S4 |
| `/b/{bank}` | S5 Questions |
| `/b/{bank}/q/{question}` (`?v={version}` `&variant={n}`) | S6 Question page (Try + assistant) |
| `/b/{bank}/new` | S7 Describe |
| `/b/{bank}/q/{question}/edit` | S11 Editor |
| `/b/{bank}/q/{question}/versions` (`?compare=a..b`) | S13 Versions & compare |
| `/materials`, `/settings/{section}`, `/usage` | S15, S16, S17 |

Plan, Build and Review (S8-S10) are states of the question page, not routes of their own: the road bar shows
which. The `{question}` id is server-side; no server path ever reaches the browser (parity finding 4).

**How you move:**
- From **Questions**, click a row: the question **opens and previews**. Nothing is sent, billed or created
  (standing rule, Michele 2026-09-29).
- On a question, the **assistant panel** on the right is where you ask for changes. **Sending** is the act that
  starts work and can bill; the first message on a question also opens its draft, and the composer says so.
- **Edit it myself** opens the full-page editor; **Done editing** returns.
- **← All questions** returns to the list with filters kept.
- **Ctrl+K** "Go to or do…": questions, materials, actions ("Download U07.02 for Moodle", "Set the Author's effort
  to high"), settings.

**Keyboard (all listed under ? → Keyboard; no single-letter shortcut fires in a text field):**

| Keys | Action |
|---|---|
| Ctrl+K | Go to or do… |
| / | Search questions (on Questions) |
| N | New question (outside text fields) |
| Ctrl+Enter | Send (composer) |
| Ctrl+. (Cmd+. on Mac) | Stop / End the run, from anywhere. Esc never stops. |
| Alt+J | Jump to what needs you (the review, a pause, an error) |
| Ctrl+S | Save draft (editor) |
| Ctrl+Z / Ctrl+Shift+Z | Undo / redo (editor) |
| Esc | Close a dialog or sheet |

Which of these a browser lets a page take over is UNVERIFIED per browser (6.3); Ctrl+K and Ctrl+S are taken over
by many web apps.

**Widths:**

| Width | Layout |
|---|---|
| ≥ 1200 px | Question area left, assistant panel right (400-560 px, divider draggable, remembered per user). |
| 800-1199 px (tablet, 200 % zoom) | Question area full width; the assistant is a bottom sheet with one line ("Ask the assistant to change this…", or the live step while a run works) that expands to 85 % height. The run pill stays in the top bar. |
| 320-799 px (400 % zoom; phones work but are not a design target) | Single column; the editor's node table scrolls sideways inside its own box (allowed for data tables, SC 1.4.10); the PRT tree sits above it, collapsible. |

### 2.3 The assistant panel: anatomy and the cards it shows

One component, used on two pages: the **bank assistant** (Concierge) on Questions, and the **question assistant**
(Planner, with the Author and the reference picker working underneath) on a question page.

```
+------------------------------------------------------------+
| ASSISTANT · Planner ▾                Conversation  Activity |
|------------------------------------------------------------|
|  (cards, newest at the bottom; scroll; outline ▾ to jump)  |
|                                                            |
|  [ pinned live card while a build runs ]                   |
|------------------------------------------------------------|
| Looking at: Factorise a monic quadratic · version 2   ✕    |
| ┌────────────────────────────────────────────────────────┐ |
| │ Ask for a change…                                      │ |
| └────────────────────────────────────────────────────────┘ |
| 📎 Materials        Ctrl+Enter to send          [ Send ]    |
| Nothing is charged until you send.                         |
+------------------------------------------------------------+
```

- **Header**: who you are talking to, with a one-line role on hover ("Planner: plans the question with you and
  reviews every draft"). **▾** opens the model popover (E3):

  ```
  ┌ Who does what ─────────────────────────────────────────────┐
  │ Planner          Grok 4.6        effort  [ medium ▾ ]      │
  │ Author           Grok 4.6        effort  [ low ▾ ]   ☑ on  │
  │ Reference picker Claude Haiku 4.5   (no effort setting)    │
  │ Changes apply from each one's next turn.                   │
  │ Preset: Recommended · [ Change in Settings ]               │
  │ ⋯ Talk to the Concierge instead                            │
  └────────────────────────────────────────────────────────────┘
  ```
  Models shown are today's recommended set (`agents/agent_settings.py:225-235`, checked); a user's real list
  comes from their keys (6.1).
- **Conversation | Activity** tabs. Activity is the run log (E2), newest at the bottom, timestamps on the left:

  ```
  10:02:11  Planner     Plan locked in
  10:02:12  —           Build 2 starts
  10:02:15  Reference   Chose: Inputs/Input_syntax.md, Answer_Tests/Form.md, Feedback.md   (real file names; the pick is ILLUSTRATIVE)
  10:02:16  Author      Writing the draft (attempt 1 of 3)
  10:03:01  STACK       Found a problem: "Error(s) in question-variables: …"
  10:03:02  Author      Writing the draft (attempt 2 of 3)
  10:03:44  STACK       Passed: 4 question tests run, 1 mark to confirm
  10:03:45  Planner     Reviewing the draft
  10:04:20  Planner     Read Chapter 2 - Systems.pdf, pages 3-4                        (D9, NEEDS SERVICE)
  ```
- **Composer**: the "Looking at" chip (C10) when a selection would travel; 📎 attaches a file from Materials;
  Ctrl+Enter sends; **Send becomes ■ Stop** while anything runs (C3); at a build pause the composer is replaced by
  a Continue bar; the caption "Nothing is charged until you send." always.

**Card kinds and their sources** (C1). The front end is one reducer over the replayed events.

| Card | Looks like | Built from (events today) |
|---|---|---|
| Agent message | Monogram (C, P), name, text with maths; Author and reference picker never appear as bubbles | `message` (Author reduced to its human part, Retriever hidden: parity C3) |
| Your message | Right-aligned; a small "while looking at U07.02 v3" above it when a selection rode along | `user/message` + `interface/selection_note` |
| Thinking | Live: a 6-line box pinned to the newest line under the agent's name. Done: "▸ Thought for 18 s" opening the full text | `thinking`; live text via `live_version` (`agents/event_stream.py:140-168`) |
| Handoff line | "→ The Planner takes over for *Factorise a monic quadratic*." | Planner start / `navigation` |
| Status line | Muted, one line, plain words only ("Looked through the bank: 17 questions") | `status`, `tool_call` through `ui/run_status.py:38-76` (checked) |
| Plan card | Teacher rows (S8) + "Build it" | Planner plan message + `finalize_plan` (NEEDS SERVICE: the plan's sections as structured data, or parsed from the plan text) |
| Build card | Checklist (2.6), pinned while live, collapses to one line when done | `round_start`, build steps, `check_failed` / `check_passed` |
| Pause card | "Build 2 starts next, with the Author on high effort, as you agreed. [Continue]" | `build_round_pause` (`agents/planned_authoring.py:682`) |
| Review card | The Planner's words + facts from STACK + marks to confirm + decision bar (S10) | Planner message + build result's qtest observations |
| Your-edit card | "You edited by hand: Question text, prt_ans1. Saved as a draft. The Planner sees this with your next message. [Tell the Planner now]" (C8) | `user/human_edit` |
| Receipt card | "Added to your bank as version 3. [Download for Moodle]" (driven by the recorded decision, C7) | `pr_merged`, `human_edit`, export |
| Safety card | "The Concierge wants to delete *U3.08* from your bank. [Delete it] [Don't]" (C9) | NEEDS SERVICE: a code gate that pauses the tool call |
| Error card | One sentence, what is safe, one way out, ▸ Technical details | `error` + a plain-words category (NEEDS SERVICE: today a string, parity §3 item 5) |
| File chip | "Read: Chapter 2 - Systems.pdf, pages 3-4" | NEEDS SERVICE (D9 unbuilt) |
| End card | "This conversation is over. *U07.02*: added to your bank. [Start a new conversation]" | `finished` + `describe_session_ending` (`ui/run_status.py:189-207`) |

Rules: one live card at a time, pinned above the composer; older drafts' cards go quiet ("Older draft · Show
anyway"); a replaced plan says "Replaced by the plan below"; machine text never appears raw (no XML, no tool-input
dicts, no `[[interface-navigation]]` marker).

### 2.4 The screens

Wireframes at ~1440 px. Each lists its **primary** (the one filled button), real copy, states, and tablet layout.

#### S1. Welcome and sign in

```
+-------------------------------------------------------------------------------------------------------------------+
|  [◇ App]                                                                                  Help    English ▾       |
+-------------------------------------------------------------------------------------------------------------------+
|                                                                                                                   |
|        Write STACK questions with an AI assistant that checks its work.                                           |
|                                                                                                                   |
|        Describe the question you want. The assistant plans it with you, writes it and tests it with STACK.        |
|        You try it as a student, then download it for Moodle.                                                      |
|                                                                                                                   |
|        [  Continue with GitHub  ]                                                                                 |
|        Continue with Forgejo · coming later                                                                       |
|                                                                                                                   |
|        Signing in only tells us who you are. You choose where your questions live in the next step.               |
|        Your questions stay in your own space, with every version; we never hold the only copy.                   |
|        No GitHub account? Create one, free ↗                                                                      |
|                                                                                                                   |
|        ●──────○──────○──────○      Sign in · Your bank · AI access · Ready                                        |
|                                                                                       Terms · Privacy · What we store |
+-------------------------------------------------------------------------------------------------------------------+
```

- **Primary:** Continue with GitHub. Identity only; no repository permission is asked here (D7).
- **Working:** "Waiting for GitHub…" on the button.
- **Error, cancelled:** "You didn't finish signing in on GitHub. Nothing was changed. [Try again]"
- **Error, unreachable:** "We can't reach GitHub right now. Try again in a minute. GitHub's status page ↗"
- **Returning user:** straight to the last question or run (flow 9 "Page refreshed").
- **Tablet:** same, single column.

#### S2. Setup: your bank

```
+-------------------------------------------------------------------------------------------------------------------+
|  [◇ App]                                                                              Signed in as @mpancera      |
+-------------------------------------------------------------------------------------------------------------------+
|   ●──────●──────○──────○                                                                                          |
|   Where should your questions live?                                                                               |
|   Your bank keeps all your STACK questions and every version of each one, in your own GitHub space.               |
|   It is not Moodle's question bank: you move a question into Moodle by downloading it.                            |
|                                                                                                                   |
|   ┌──────────────────────────────┐  ┌──────────────────────────────┐  ┌──────────────────────────────┐            |
|   │ ◉ Start a new, empty bank    │  │ ○ Use a bank I already have  │  │ ○ Try a sample bank first    │            |
|   │   Best if this is your       │  │   For example one a          │  │   Read-only. Look around and │            |
|   │   first time.                │  │   colleague shares with you. │  │   try questions before you   │            |
|   │   Name [ stack-questions  ]  │  │   [ Choose on GitHub ↗ ]     │  │   set anything up.           │            |
|   │   Only you and people you    │  │                              │  │                              │            |
|   │   invite can see it.         │  │                              │  │                              │            |
|   └──────────────────────────────┘  └──────────────────────────────┘  └──────────────────────────────┘            |
|                                                                                  [ Back ]   [ Create my bank ]     |
+-------------------------------------------------------------------------------------------------------------------+
```

- **Primary** follows the chosen card: `Create my bank` / `Use this bank` / `Open the sample`.
- **Choose on GitHub:** opens GitHub's own "which repositories may [App] use?" page (GitHub App install, D7) in a
  new tab; this page says "Finish on GitHub, then come back here. This page will notice." and then lists the
  repositories granted.
- **Checking an existing bank:** "Looking inside *algebra-questions*… found 21 questions."
  - gitsync layout suspected (`top/` with flat `.xml`): "This looks like a bank kept in step with Moodle by the
    gitsync plugin. Is that right? ◉ Yes: renaming and deleting stay in Moodle ○ No, it's an ordinary bank
    [Continue]" (detect, then confirm: CLAUDE.md's wrong-folder warning).
  - compact XML found: "3 questions are stored in a short form that Moodle may import wrongly. They'll be saved in
    the full form the next time anyone saves them. [Which ones?]" (import-safe rule).
  - empty: "This one is empty. That's fine: it becomes your bank."
  - unknown files: "We don't see any STACK questions here. Use it as an empty bank, or choose another?"
- **Error, read-only:** "You can look at the questions in *algebra-questions* but not save to it. To save, ask its
  owner for write access, or start your own bank. [Use it read-only] [Start my own instead]"
- **Error, name taken:** "A bank called *stack-questions* already exists in your GitHub space. [Use it] [Choose
  another name]"
- **Error, creating refused:** "GitHub didn't let [App] create the bank. Your account or organisation may not allow
  apps to create them. Create an empty one on GitHub, then choose it here. [How ↗] [Choose on GitHub]" (whether a
  GitHub App can create a repository in a personal account is UNVERIFIED: CC flag 5, TF F7).
- **Sample bank:** Questions opens with a ribbon "You're looking at a sample bank. Nothing here is yours, and
  nothing is billed. [Set up my own bank]". Its questions must be import-safe, house-rule copies (TF F12; Q12).
- **Done:** "Your bank is ready." → S3.
- **Tablet:** cards stack; the selected one expands.

#### S3. Setup: AI access

Two variants; the server decides which (or shows both) so pricing stays open.

```
 BRING YOUR OWN KEY                                                  AI INCLUDED (metered)
 ┌─────────────────────────────────────────────────────────────┐    ┌──────────────────────────────────────────────┐
 │ ●──────●──────●──────○                                      │    │ ●──────●──────●──────○                       │
 │ Connect an AI service                                       │    │ The assistant is ready to use.               │
 │ The assistant runs on an AI model from a provider you       │    │ Your plan includes AI use up to [allowance]  │
 │ choose. The provider bills you directly.                    │    │ a month. See what you've used any time in    │
 │                                                             │    │ Usage. We'll ask before you go over.         │
 │ Provider [ Anthropic (Claude) ▾ ]                           │    │                                              │
 │          Anthropic · xAI (Grok) · DeepSeek · OpenRouter ·   │    │ ▸ I'd rather use my own AI key               │
 │          Other (OpenAI-compatible address)                  │    │                                [ Continue ]  │
 │ Key      [ paste your key here                    ]         │    └──────────────────────────────────────────────┘
 │          What's a key, and where do I get one? ▸            │
 │          (opens: "A key is a password that lets [App] use   │
 │          your account with the provider. Create one on      │
 │          their site: Anthropic console ↗. It takes about    │
 │          5 minutes and needs a payment method there.")      │
 │                                                             │
 │ ▸ Skip for now: you can browse, try and edit questions,     │
 │   but not ask the assistant                                 │
 │                                       [ Back ] [ Test and save ] │
 └─────────────────────────────────────────────────────────────┘
```

- **Primary:** Test and save (BYOK) / Continue (metered).
- **Testing:** "Testing with Anthropic… (one tiny request; your provider may count it)".
- **Works:** "✓ Works. Saved and encrypted. We'll never show it again, not even to you." The field empties into a
  row "Anthropic key · added today".
- **Refused:** "Anthropic refused this key. It may be mistyped, expired or revoked. Copy it again from your
  Anthropic account and paste it here." (from `ui/run_status.py`'s crash text, without ".env and restart",
  parity C12).
- **No credit:** "The key works, but the account behind it has no credit. Add credit on Anthropic's site, then
  test again."
- **Unreachable:** "We couldn't reach Anthropic to test the key. [Try again] [Save without testing]"
- **Other (OpenAI-compatible):** reveals "Service address (https only)" and "Model name". NEEDS SERVICE: an
  allow-list or SSRF guard (CC flag 7c).
- **Done:** the assistant's preset is computed **from the providers you have keys for** (6.1).
- **Tablet:** single column.

#### S4. Setup: ready

```
|   ●──────●──────●──────●                                                                                          |
|   You're set up.                                                                                                  |
|   Bank: stack-questions (new, empty) · AI: Anthropic key · New questions in: English ▾                            |
|                                                                                                                   |
|   [ Make my first question ]          Look around first →                                                         |
|                                                                                                                   |
|   Optional: your Moodle import page, so "Download for Moodle" can open it for you.                                |
|   [ https://moodle.your-school.example/question/bank/importquestions/…            ]   How do I find it? ▸         |
```

- **Primary:** Make my first question → S7. "Look around first" → S5. The Moodle address is asked again at the
  first download (S14).
- **Resuming setup** later lands on the first unfinished step.

#### S5. Questions (the bank)

```
+-------------------------------------------------------------------------------------------------------------------+
| [◇ App]  Linear algebra ▾   Questions   Materials                 [ + New question ]                    ?   (M)    |
+-------------------------------------------------------------------------------------------------------------------+
| [ Search questions, idnumbers, tags…      ]  Folder: All ▾  Status: All ▾  Language: All ▾   Updated 2 min ago ↻ |
|                                                                                       [ Ask about your bank ]     |
|-------------------------------------------------------------------------------------------------------------------|
| ☐ ▾ linear-algebra · 15 questions                                                                                 |
| ☐   Determine a cartesian equation of the plane       TS.AL.U7.02   it · en   ● In bank · v3   30 Sep              |
| ☑   Bilinearity Orthonormal basis                     no idnumber   it · en   ● Draft · saved 30 Sep              |
| ☑   Determine parameter for invertible matrix         no idnumber   it · en   ● In bank · v2   19 Aug              |
| ☐   Ax=0 admits non trivial solutions                 no idnumber   it · en   ● In bank · v4   08 Sep              |
| ☐ ▾ on-demand · 6 questions                                                                                       |
| ☐   Factorise a monic quadratic (randomised)          no idnumber   en        ● New · draft    3 Oct              |
|-------------------------------------------------------------------------------------------------------------------|
| 2 selected:   [ ⬇ Download for Moodle ]   [ Test with STACK ]    Clear                                            |
+-------------------------------------------------------------------------------------------------------------------+
```

Titles and folders are real reference file names; idnumbers, versions, dates and statuses are ILLUSTRATIVE.

- **Primary:** `+ New question`. A row click opens S6 (preview only).
- **Row:** title · idnumber or "no idnumber" · languages · status badge (word + colour) · last change. Tags on hover
  and as a filter. A question that so far exists only as a new draft **is listed** ("New · draft"; fixes
  `ui/navigation_row.py:433-436`). With "Show technical names": the file path and the draft's branch in grey.
- **Bulk bar** (E5) appears when a row is ticked. Only actions that create nothing: Download for Moodle (one file,
  S14), Test with STACK (runs every ticked question's question tests; results as a column: "✓ 6 of 6", "✗ 2 of 8",
  "Doesn't build").
- **Ask about your bank** opens the bank assistant (Concierge) as the right panel. Its greeting is computed, no
  model call (`agents/concierge_session.py:100-125`), minus today's "Type 'stop' to abandon…" sentence:
  "Hi Michele. *Linear algebra* has 21 questions; 2 have drafts open. Ask me what's in it or what's unfinished."
  Chips that fill the box and never send: "Which questions have a draft open?" · "Which questions have no
  idnumber?" · "Find questions about planes". Bank-changing actions it proposes go through a safety card (C9).
- **Empty bank:** "Your bank is empty. Describe your first question and the assistant does the rest. [+ New
  question]  Already have questions in Moodle? [Bring in a Moodle XML file]" (NEEDS SERVICE: import and expand
  on the way in, TF F15; Q13).
- **Loading:** skeleton rows, "Opening your bank…" (first open downloads the bank, ~1.7 s measured in the dev UI,
  `agents/app_service.py:372-377`).
- **Error:** "We couldn't open *Linear algebra*: [App] no longer has access to it on GitHub. [Give access again ↗]"
  / "We can't reach GitHub right now. [Try again]".
- **No results:** "No question matches 'eigen'. [Clear search]"
- **Tablet:** idnumber and language fold under the title; the bulk bar docks at the bottom.

#### S6. A question (Try it + assistant)

```
+-------------------------------------------------------------------------------------------------------------------+
| top bar                                                                                                           |
+-------------------------------------------------------------------------------------------------------------------+
| ← All questions   Factorise a monic quadratic (randomised)                      Version 2 of 2 · current ▾    ⋯   |
| Plan ── Build ── Review ── ◉ In your bank ── Downloaded                                     [ ⬇ Download for Moodle ] |
|-------------------------------------------------------------------------------------------------------------------|
| TRY IT AS A STUDENT                                                    | ASSISTANT · Planner ▾  Conversation Activity |
| Variant [ 1 ▾ ]  [↻ New variant]                                        |                                          |
| ┌───────────────────────────────────────────────────────────────────┐ | (empty)                                  |
| │ Factorise the following expression completely:                   │ | Ask for a change to this question, for    |
| │                         x² − x − 6                                │ | example "make the roots go up to ±9".     |
| │ [ (x-3)*(x+2)                    ]                                │ |                                          |
| │ Your last answer was interpreted as: (x − 3)·(x + 2)              │ |                                          |
| │ [ Check ]                                                         │ | Looking at: version 2              ✕     |
| │ ✓ Correct      Mark 1.00 out of 1.00                              │ | ┌──────────────────────────────────────┐ |
| └───────────────────────────────────────────────────────────────────┘ | │ Ask for a change…                    │ |
| Fill in correct answers · Start again                                  | └──────────────────────────────────────┘ |
| ▸ Worked solution                                                      | 📎 Materials              [ Send ]         |
| ▸ Teacher's view: variant number, note, teacher's answers and marks    | Sending opens a draft. Your bank's current|
| [ Edit it myself ]                                                     | version doesn't change. Nothing is charged|
|                                                                        | until you send.                           |
+-------------------------------------------------------------------------------------------------------------------+
```

P1's real question text; the numbers are one variant worked out by hand (α = 3, β = −2), seed UNVERIFIED.

- **Primary (the next step on the road):** in the bank with no draft → **Download for Moodle**; with a draft →
  **Add to bank** (Download the draft stays in ⋯); while a build runs → none.
- **Try it:** real inputs through our STACK proxy (D10): live validation (STACK's own text), **Check** (Moodle's
  label), verdict **Correct / Partially correct / Incorrect** with the mark, **Fill in correct answers**, **Start
  again**, **New variant** or the `Variant 2 of 5 ▾` menu when the question lists deployed variants, **Language ▾**
  for a multilingual question (parity E2-E5).
- **Version menu:** "Version 2 of 2 · current · 1 Oct", "Version 1 · 28 Sep", and on top "Draft · saved 30 Sep
  (not in your bank yet)". An older version shows an amber bar: "You're looking at version 1, not the current one.
  [Go to current] [Make this the current version again]" (revert = a new draft with that content, then Add to
  bank; NEEDS SERVICE).
- **Teacher's view** (collapsed; parity E7): variant number, question note, each input's teacher's answer, the mark
  the teacher's answers get per tree, and a red line when below full marks: "⚠ Your own answer gets 0.5 in
  prt_ans1. Students who give the right answer would lose marks. [Ask the assistant to fix it] [Edit it myself]".
- **⋯ menu:** Edit it myself · Versions & compare · Download for Moodle · Show on GitHub ↗ (link from the
  repo-host interface; reads "Show on Forgejo" there) · Rename / Delete (refused with a reason on a gitsync bank).
- **Loading:** the old render stays and crossfades (parity E3); first load "Preparing the question…"; after 3 s
  "Still preparing this question in STACK…" (a Parsons question measured 1.35 s, up to 8.8 s in a burst,
  `ground_content.md` §2.4).
- **Error, doesn't build:** "This version can't be shown. STACK says: *Error(s) in question-variables: …* [Ask the
  assistant to fix it] [Edit it myself]" (the proxy can read STACK's real message, `ground_content.md` §2.3).
- **Error, engine down:** "STACK, the question engine, isn't answering right now, so we can't show the question.
  Your questions are safe. We'll try again by ourselves. [Try now]"
- **Tablet:** the assistant is a bottom sheet; Download stays in the header.

#### S7. New question: describe it

```
+-------------------------------------------------------------------------------------------------------------------+
| ← Cancel     New question                                                                                         |
| ◉ Plan ── Build ── Review ── In your bank ── Downloaded                                                           |
|-------------------------------------------------------------------------------------------------------------------|
|   What question do you want?                                                                                      |
|   Write it the way you'd explain it to a colleague. The assistant asks about anything unclear before it writes.  |
|   ┌───────────────────────────────────────────────────────────────────────────────────────────────────────────┐   |
|   │ Students factorise a monic quadratic x^2+bx+c whose two roots are different random whole numbers between  │   |
|   │ -5 and 5, not zero. One answer box. Only the factorised form gets marks. If they're wrong, remind them to │   |
|   │ look for two numbers that multiply to c and add to b.                                                     │   |
|   └───────────────────────────────────────────────────────────────────────────────────────────────────────────┘   |
|   📎 Use something from my materials                                                                              |
|   Ideas (click to start from one):                                                                                |
|     "A Venn diagram with random counts: how many students are in the shaded region?"                              |
|     "Use Gram-Schmidt to find an orthonormal basis of a span in R^4, as one matrix"                               |
|     "Cartesian equation of a plane through P, parallel to a given plane, plus a concept check"                   |
|                                                                                                                   |
|   Save it in [ on-demand ▾ ]    Languages [ English ▾ ] + add a language    ▸ More: idnumber, tags                |
|                                                                                                                   |
|   Starting creates a draft of this question in your bank.                                                         |
|   Nothing is charged until you press Start planning.                               [ Start planning ]             |
+-------------------------------------------------------------------------------------------------------------------+
```

The brief restates P1; the ideas restate P5, P3 and P2.

- **Primary:** Start planning, disabled while the box is empty ("Describe the question first").
- **Ideas** fill the box (C5); they never start anything.
- **No AI access:** the button reads `Add an AI key to start` and opens Settings → AI access as a side sheet,
  returning with the text kept.
- **Starting:** → S8 with the description as the teacher's first message. NEEDS SERVICE: a direct "Planner on a
  new question with this brief" entry (TF F1; Q2). Today's fallback: the Concierge takes one turn, shown as one
  compact message ("Concierge · finds your way around your bank: I've made a place for this question in
  *on-demand*. → The Planner takes over.").
- **A run is already going on another question:** "The assistant is still working on *U09.08*. Wait for it, or
  stop it and start this one? [Go to U09.08] [Stop it and start]" (one run per user in v1).

#### S8. Plan

While no draft exists, the conversation takes the page width (max 760 px, centred); the question area is a slim
strip "The draft appears here once it passes STACK's tests".

```
+-------------------------------------------------------------------------------------------------------------------+
| ← All questions   New: Factorise a monic quadratic                   ( ● Planner is thinking   [■ Stop] )          |
| ◉ Plan ── Build ── Review ── In your bank ── Downloaded                                                           |
|-------------------------------------------------------------------------------------------------------------------|
|                 You   Students factorise a monic quadratic x^2+bx+c whose two roots are different …              |
|                                                                                                                   |
|                 P  Planner · plans the question with you                                                          |
|                    ▸ Thought for 11 s                                                                             |
|                    Two quick questions before I write the plan:                                                   |
|                    1. Should (x+2)(x−3), the same factors in the other order, get full marks? I'd say yes.        |
|                    2. Should the expanded x² − x − 6 get no marks, since the point is to factorise? I'd say yes. |
|                                                                                                                   |
|                 You   Yes to both.                                                                                |
|                                                                                                                   |
|                 P  Planner                                                                                        |
|                 ┌ PLAN ──────────────────────────────────────────────────────────────────────────────────────┐    |
|                 │ What students see   Factorise x² + bx + c completely. One answer box.                       │    |
|                 │ What changes        Two different whole-number roots between −5 and 5, never 0.             │    |
|                 │ How it's marked     Full marks for the factorised form, factors in any order.              │    |
|                 │                     The expanded expression gets no marks. Decimals are refused, not marked.│    |
|                 │ What they're told   If wrong: "Look for two numbers that multiply to c and add to b."      │    |
|                 │                     Afterwards: a worked solution with the two numbers.                    │    |
|                 │ Answers we'll test  The right factors · the factors in the other order (full marks) ·      │    |
|                 │                     the expanded expression (no marks) · wrong signs (no marks)            │    |
|                 │ Languages           English                                                                │    |
|                 │ Your defaults       Penalty 0 for wrong tries                                              │    |
|                 │ ▸ The plan as the Planner wrote it                                                         │    |
|                 └────────────────────────────────────────────────────────────────────────────────────────────┘    |
|                 [ Build it ]     Want something different? Type it below.                                        |
|                 ┌──────────────────────────────────────────────────────────────────────────────────────────┐      |
|                 │ Reply to the Planner…                                                                    │      |
|                 └──────────────────────────────────────────── Ctrl+Enter ── [ Send ] ─────────────────────┘      |
+-------------------------------------------------------------------------------------------------------------------+
```

- Plan rows are the Planner's plan sections in teacher words (GOAL, STRUCTURE, RANDOMIZATION, ANSWER TESTS,
  FEEDBACK, PRT/QTEST SUGGESTIONS, ADDITIONAL LANGUAGES: `agents/planner.py:145-155` per CC; ILLUSTRATIVE as a
  Planner output). "Answers we'll test" is C6.
- **Primary:** Build it while a plan card shows; otherwise Send.
- **Build it** sends a visible message "Build it." in your name; the Planner locks the plan (`finalize_plan`).
- **Changing the plan:** type; the new card replaces the old ("Replaced by the plan below").
- **Working:** run pill + live thinking under "Planner"; the composer's Send is ■ Stop.
- **Error:** an error card (flow 9); "The conversation so far is kept on this question's draft."
- **Tablet:** full width; Build it sticks to the bottom.

#### S9. Build

```
+-------------------------------------------------------------------------------------------------------------------+
| ← All questions   New: Factorise a monic quadratic    ( ● Checking with STACK · attempt 2 of 3 · 1:44  [■ Stop] )  |
| Plan ── ◉ Build ── Review ── In your bank ── Downloaded                                                           |
|-------------------------------------------------------------------------------------------------------------------|
| THE DRAFT                                                         | ASSISTANT · Planner ▾    Conversation  Activity |
| ┌─────────────────────────────────────────────────────────────┐  |  …                                              |
| │                                                             │  |  You  Build it.                                 |
| │   The draft appears here as soon as it passes STACK's       │  |  P  Locked in. Building now.                    |
| │   tests. You'll be able to try it while the Planner         │  | ┌ BUILD 1 ───────────────────── 1:44 [■ Stop] ┐ |
| │   reviews it.                                               │  | │ ✓ Chose 3 reference sheets          Show    │ |
| │                                                             │  | │ ✓ Attempt 1 · wrote a draft  ▸ Thought 52 s │ |
| └─────────────────────────────────────────────────────────────┘  | │ ✗ STACK found a problem                     │ |
|                                                                   | │   "Error(s) in question-variables: …"       │ |
|                                                                   | │ ✓ Attempt 2 of 3 · fixed it  ▸ Thought 31 s │ |
|                                                                   | │ ● Testing the draft with STACK…             │ |
|                                                                   | │ ○ Planner reviews the draft                 │ |
|                                                                   | └─────────────────────────────────────────────┘ |
|                                                                   | ┌─────────────────────────────────────────────┐ |
|                                                                   | │ The Planner is waiting for the build.  [■ Stop] │ |
|                                                                   | └─────────────────────────────────────────────┘ |
+-------------------------------------------------------------------------------------------------------------------+
```

- **Primary:** none. Stop (red outline) is the only prominent control, in three places at once (C3).
- The build card is C2: steps from `ui/run_status.py:66-76` (checked), lightly reworded ("Testing the draft with
  STACK"); the current row holds the live thinking box (6 lines, pinned to the newest line, "Expand" for all);
  rows shorter than 400 ms are drawn already done; the STACK error is quoted exactly with its own "▸ What this
  means" gloss when we have one.
- **Pause:** a pause card replaces the composer: "Build 2 starts next, with the Author on high effort, as you
  agreed with the Planner. [Continue] [■ Stop] · Change settings first" (only when the run emits
  `build_round_pause`).
- **The moment STACK passes** the draft appears on the left, interactive, badge "Draft · the Planner is reviewing
  it"; the editor for this question is read-only ("The assistant is writing this question. You can edit when it
  finishes, or [Stop it].", parity D3).
- **Long step:** after 3 minutes in one step: "Still writing. Long questions can take several minutes; you can stop
  at any time." (a single model call has taken up to 310 s, `ground_single_user.md`:110).
- **No cost anywhere during the run** (standing rule, `ui/run_status.py:15-18`). Elapsed time only.
- **Tablet:** a compact strip on top (current step · elapsed · Stop · Show steps); the draft below.

#### S10. Review

Scenario continues from S9 (ILLUSTRATIVE as a run). The observation is standard STACK behaviour: P1 marks with
AlgEquiv (`ground_content.md` §1.5), which treats any algebraically equal expression as right, so the expanded
form scores 1 although the plan said no marks.

```
+-------------------------------------------------------------------------------------------------------------------+
| ← All questions   New: Factorise a monic quadratic                 ( ● Waiting for you   [■ End] )                 |
| Plan ── Build ── ◉ Review ── In your bank ── Downloaded                                                           |
|-------------------------------------------------------------------------------------------------------------------|
| [ Try it ]  What changed  Question tests (4)          Draft 1 | REVIEW OF DRAFT 1                              |
| Variant [ 1 ▾ ] [↻]                                           | P  Planner · reviews every draft               |
| ┌───────────────────────────────────────────────────────────┐ |    ▸ Thought for 21 s                          |
| │ Factorise the following expression completely:           │ |    It passed STACK's tests on the second        |
| │                       x² − x − 6                          │ |    attempt. Everything in the plan is there.    |
| │ [                               ]                         │ |    One mark needs your decision.                |
| │ [ Check ]                                                 │ |                                                 |
| └───────────────────────────────────────────────────────────┘ |  FROM STACK                                     |
| Fill in correct answers · Start again                         |  ✓ Builds   ✓ 3 of 4 question tests as         |
| ▸ Worked solution   ▸ Teacher's view                          |  expected   ✓ Your answer gets full marks      |
|                                                               |                                                 |
|                                                               |  MARKS TO CONFIRM (1 left)                      |
|                                                               | ┌─────────────────────────────────────────────┐ |
|                                                               | │ A student types the expanded expression:    │ |
|                                                               | │            x² − x − 6                       │ |
|                                                               | │ You planned:  no marks                      │ |
|                                                               | │ STACK gave:   full marks (1)                │ |
|                                                               | │ Is STACK's mark what you want?              │ |
|                                                               | │ [ Yes, keep full marks ] [ No, fix it ]     │ |
|                                                               | │ Try it in the preview ←                     │ |
|                                                               | └─────────────────────────────────────────────┘ |
|                                                               |                                                 |
|                                                               | [ Add to bank ]  Confirm 1 mark first           |
|                                                               | Ask for changes…                                |
|                                                               | ⋯ Keep as draft for later · Discard this draft  |
+-------------------------------------------------------------------------------------------------------------------+
```

- **Primary:** Add to bank, disabled with the reason beside it ("Confirm 1 mark first"). Mirrors APPROVE needing
  every verdict "intended" (`agents/planner.py:862-875`, checked).
- **"Yes, keep full marks"** = verdict *intended*: the test takes STACK's result as its expectation
  (`agents/qtest_confirm.py`).
- **"No, fix it"** = verdict *bug*: the card turns into "This goes back to the Author: *a student who types the
  expanded expression should get no marks; they must factorise.* [Ask for changes now]". Ask for changes becomes
  primary; Add to bank says "A marking mistake can't go into the bank. Ask for changes, or say it's right after
  all."
- **A card whose test answer the input refused** offers only "Fix the test": "STACK didn't accept this answer as
  typed, so there's no mark to agree with." (an INVALID observation can only be "bug", `agents/planner.py:862-875`,
  checked).
- **"From STACK"** shows only facts the engine produced. The Planner's own judgement is its message, attributed.
- **What changed** (E1): Draft 1 of a new question → "This is the first draft: nothing to compare." Draft 2 →
  section diff from Draft 1; an edit of an existing question → diff from the bank's current version:

  ```
  ▾ Potential response tree prt1 › Node 1 › Answer test     AlgEquiv → FacForm          (ILLUSTRATIVE)
  ▸ Question tests                                           + 1 test: "expanded form: no marks"
    Question variables, Question text, General feedback      unchanged
    [ Show the XML difference ]
  ```
- **Question tests (4)** (E1, a tab, not open by default): every test, its description, the answer typed, expected
  vs STACK's mark, the node it ended at ("Node 1 · if true"; with technical names `prt1-1-T`).
- **Ask for changes…** opens a box "What should change?" pre-filled from any "No, fix it" cards, with
  `◉ Keep this draft and change it` / `○ Start again from scratch` (= `keep_draft`), then **Send to the Planner**.
- **Keep as draft for later** (PAUSE): "Kept as a draft. It stays on this question until you come back."
- **Discard this draft** (ABANDON) asks once: "Discard this draft? Your bank keeps its current version; the draft's
  work is deleted. [Discard] [Keep it]".
- **Failed build** (3 attempts, no pass): no Add to bank. "It didn't pass STACK's tests after 3 attempts. The last
  problem was: *…*" with **Try again with a hint…** (primary), **Open the draft in the editor**, **Keep as draft
  for later**, **Discard**.
- **How a click reaches the Planner:** Q1. Whatever is chosen, the click appears in the conversation as a visible
  line in your name ("Your decision: Ask for changes. The expanded form must get no marks."), and the receipt card
  that follows is driven by what the Planner recorded (C7).
- **After Add to bank:** the road moves to "In your bank", receipt card "Added to your bank as version 1", toast,
  and the primary becomes **Download for Moodle**. A plan with extra languages runs a short Translation build and a
  shorter review ("The translations are done. Add them to the bank?", `agents/planner.py:597-617` per CC).
- **Arrival:** if the teacher has not moved since the build began, focus moves to "Review of Draft 1"; otherwise the
  pill shows "Review ready" and a polite announcement plays (E9).
- **Tablet:** the review panel on top, collapsible to "1 mark to confirm · Add to bank"; the preview below.

#### S11. Edit it myself (the Moodle-like editor)

Full page. Detailed spec in 2.7.

```
+-------------------------------------------------------------------------------------------------------------------+
| ← Done editing   Bilinearity Orthonormal basis    ● Draft (from version 5)     ✓ Builds   ⚠ 1 problem ▾          |
| ↶ Undo  ↷ Redo   2 changes since last save ▾                         [ Run question tests ]  [ Save draft ]  Add to bank |
|-------------------------------------------------------------------------------------------------------------------|
| Jump to: Variables · Text · Feedback · Inputs · Trees · Options · Tests      | PREVIEW · follows your edits  ⦿ live |
| ▸ General              Question name · Default mark 1                        | ┌──────────────────────────────────┐ |
| ▸ Question variables   18 lines · a random invertible 4×4 matrix             | │ Let V ⊂ R⁴ be the subspace       │ |
| ▸ Question text        what students see · it · en                           | │ spanned by v₁ = …, v₂ = …, v₃ = …│ |
| ▸ Specific feedback    where each tree's feedback appears                    | │ Use the Gram-Schmidt process …   │ |
| ▸ General feedback     the worked solution, shown after answering           | │ [ 4×3 matrix input ]             │ |
| ▸ Question note        tells random variants apart                           | │ [ Check ]                        │ |
| ▸ Input: ans1          an answer box · Matrix · teacher's answer ta1         | └──────────────────────────────────┘ |
| ▾ Potential response tree: prt_ans1    how ans1 is marked · 5 nodes          | Variant [ 1 ▾ ]  Language [ en ▾ ]   |
|   Question value [1]  Auto-simplify [Yes ▾]  Feedback style [Standard ▾]    |                                      |
|   ▸ Feedback variables (7 lines)                                             |                                      |
|   ┌ Tree ───────────────────────────────────────────────────────┐            |                                      |
|   │ (1)─F─▶(2)─F─▶(3)─F─▶(4)─F─▶(5)─F─▶ 0                       │            |                                      |
|   │  │T     │T     │T     │T     │T                             │            |                                      |
|   │  1      1     0.5    0.4    0.25                            │            |                                      |
|   └─────────────────────────────────────────────────────────────┘            |                                      |
|   #  Answer test  SAns         TAns  If true          If false         Fb    |                                      |
|   1  AlgEquiv     ans1         ta1   = 1 · stop       = 1 · node 2           |                                      |
|   2  AlgEquiv     orthonormal  true  = 1 · stop       = 1 · node 3           |                                      |
|   3  AlgEquiv     orthogonal   true  = 0.5 · stop     = 0 · node 4     T     |                                      |
|   4  AlgEquiv     col12_ok     true  = 0.4 · stop     = 0 · node 5     T     |                                      |
|   5  AlgEquiv     col1_ok      true  = 0.25 · stop    = 0 · stop       T F   |                                      |
|   [ + Add node ]                                         Delete this tree…    |                                      |
| ▸ Options              Simplify · Assume positive · feedback messages        |                                      |
| ▸ Multiple tries       Penalty 0                                             |                                      |
| ▸ Tags                 U09 · gram-schmidt                                    |                                      |
| ▸ Question tests (6)   6 of 6 as expected at last run                        |                                      |
| ▸ Deployed variants    none                                                  |                                      |
+-------------------------------------------------------------------------------------------------------------------+
```

P3's real tree (`ground_content.md` §1.5): five nodes, numbered from 1 as Moodle does. Node 1's SAns shows the
input name `ans1` because the fields file omits it (§1.4). Nodes 1-2's false score 1 is what the file says; node
3's false score is shown as 0 because the file states none and the bank stores the expanded form. Tags and the
problem count are ILLUSTRATIVE.

#### S12. Save draft and Add to bank

First Save draft on a question (once per user):

```
┌ Saved as a draft ─────────────────────────────────────────────────────────────────────────┐
│ Your change is saved as a draft of this question. Every save is kept.                     │
│ Your bank's current version doesn't change until you press "Add to bank", so colleagues   │
│ and anyone downloading it still get the current one.                                      │
│ ▸ What happens on GitHub? (a branch and a pull request, for the curious)                  │
│                                                       [ Got it ]  ☐ Don't show this again │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

Add to bank (from S6, S10, S11):

```
┌ Add this draft to your bank? ─────────────────────────────────────────────────────────────┐
│ It becomes version 6, the current one. Version 5 stays in the history.                   │
│ What changed: Potential response tree prt_ans1 (node 3), Multiple tries.  [See the changes]│
│ Question tests: 6 of 6 as expected (run 2 min ago).                                       │
│                                                         [ Cancel ]   [ Add to bank ]      │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Save draft states:** Saving… (on the button) → "Saved · just now". Nothing changed → greyed, "Nothing to save".
  While the assistant is working → greyed, "Save when the Planner is done" (C11; `save_blocked`).
- **Several drafts already open** (an old bank): "This question has 2 drafts. Save into which? ◉ Draft from 30 Sep
  (newest) ○ Draft from 12 Sep ○ A new draft" (`save_needs_a_choice`, shown at once, unlike TODO.md:25).
- **The draft moved on** (the Author saved Draft 3): "The draft changed since you opened it. [Load Draft 3] [Save
  mine on top]".
- **A colleague added a newer version:** "A colleague added version 6 to the bank 5 minutes ago. Your draft is based
  on version 5. [See what they changed] [Save mine as a draft anyway]"; Add to bank then asks to compare first.
- **Your-edit card** (C8) when a conversation with the Planner is open.
- **Add to bank on a shared bank** (Settings → Banks "When I save" = keep as draft, recommended) stays a deliberate
  click; "Add to the bank straight away" exists only for banks marked "only I use this" (NEEDS SERVICE: the human
  merge, Q3).
- **Add to bank on a gitsync bank:** note "Moodle picks this up the next time your administrator's gitsync runs."
- **Errors:** flow 9.

#### S13. Versions & compare

```
+-------------------------------------------------------------------------------------------------------------------+
| ← Back to the question   Bilinearity Orthonormal basis · Versions                                                 |
|-------------------------------------------------------------------------------------------------------------------|
| ☐  Draft · saved 30 Sep         "Penalty 0 on every node"                 not in your bank yet     [ Open ]       |
| ☑  Version 5 · current · 19 Aug  "Gram-Schmidt regrade"                                            [ Open ]       |
| ☑  Version 4 · 19 Aug           "Human edit: question text"                                       [ Open ]       |
| ☐  Version 3 · 17 Aug …                                                                                           |
|                                             2 selected   [ Compare ]                                              |
|-------------------------------------------------------------------------------------------------------------------|
| COMPARE  version 4 → version 5                                                                                    |
| ▾ Potential response tree prt_ans1                                                                                |
|     Node 3 › If true › Score         0.5 → 0.5   (unchanged)                                                      |
|     Node 4 › SAns                    col2_ok → col12_ok                                                           |
| ▸ Question tests                     + test 4 "Orthonormal frame NOT contained in V…"                             |
|   Question variables · Question text · General feedback    unchanged                                              |
| [ Show the XML difference ]   [ Make version 4 the current version again ]                                        |
+-------------------------------------------------------------------------------------------------------------------+
```

Notes and diffs are ILLUSTRATIVE (commit subjects are shown as history notes; the test description is U09.08's
real QTEST 4). With technical names: commit ids and branch names in grey.

- **Primary:** Compare (enabled with two ticked).
- **Empty:** "This question has one version so far."
- **Loading:** "Reading the history…" (versions are never cached, parity B3).
- **Error:** "We couldn't read this question's history from GitHub. [Try again]".

#### S14. Download for Moodle

```
┌ Download for Moodle ──────────────────────────────────────────────────────────────────────────┐
│ Before you download, we looked for problems Moodle would trip on:                            │
│ ⚠ Input ans2 has no [[validation:ans2]] tag. Moodle refuses such a question on import.      │
│   [ Add it for me ]  [ Go there ]                                                            │
│                                                                                              │
│ ⬇ factorise-a-monic-quadratic.xml   (version 2, the current one)        [ Download ]         │
│                                                                                              │
│ Then, in Moodle:                                                                             │
│ 1. Open your import page                         [ Open my Moodle import page ↗ ]            │
│ 2. Choose "Moodle XML format".                                                               │
│ 3. Drop this file in and press Import.                                                       │
│ The file has every setting written out, so Moodle can't fill anything in with its own        │
│ defaults. We never connect to your Moodle: you import the file yourself.                     │
│                                                                                 [ Done ]     │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```

The validation-tag problem is ILLUSTRATIVE for P1 (which has the tag); the check is E7.

- **Primary:** Download. A browser download, never a file on our server (parity finding 8). Always the import-safe
  form (standing rule).
- **"Add it for me"** makes the edit as an unsaved change and opens S11 at that spot; download waits for Save draft
  (or "Download my unsaved edit" for a one-off).
- **No import page yet:** step 1 reads "Paste your Moodle import page address once and we'll remember it: [ https://…
  ] [Save] How do I find it? ▸" ("In Moodle, open your course → Question bank → Import, then copy the address
  bar.").
- **A draft:** "This is the draft, not your bank's current version. [Download the current version instead]".
- **Several questions** (from the S5 bulk bar): one file; "2 questions · U07.02, U07.03 · current versions". A
  question that doesn't build: "U07.03 has a problem STACK reports, so Moodle would likely refuse it. [Download
  the others] [Open U07.03]". (Whether one multi-question file imports cleanly in every Moodle version is
  UNVERIFIED; it is the usual format.)
- **gitsync bank:** "This bank is kept in step with Moodle by gitsync; questions you add to the bank arrive through
  it. The download is for a one-off."
- **Done:** the road's last step lights: "Downloaded 3 Oct (version 2)".

#### S15. Materials

```
+-------------------------------------------------------------------------------------------------------------------+
| top bar · Materials                                                                                               |
|-------------------------------------------------------------------------------------------------------------------|
| Your materials                                                                              [ ⬆ Add files ]       |
| Notes, worksheets and exams the assistant can read when it writes your questions.                                 |
| PDF, Word, LaTeX (.tex), Markdown, text. Only you and the assistant working for you can see them.                |
|-------------------------------------------------------------------------------------------------------------------|
| Chapter 2 - Systems.pdf         40 pages    ✓ Ready              Seen in 2 questions ▸    ⋯                        |
| Exam June.tex                   —           ◌ Reading… 60%                                 ⋯                        |
| scan_ex_sheet.pdf               3 pages     ⚠ No text found      [What can I do?]          ⋯                        |
| ┌ Drop files here ───────────────────────────────────────────────────────────────────────────────────────────┐   |
|-------------------------------------------------------------------------------------------------------------------|
| A file's text is treated as content, never as instructions: nothing in a file can make the assistant change your  |
| bank without asking you.                                                                                          |
+-------------------------------------------------------------------------------------------------------------------+
```

File names, sizes and counts are ILLUSTRATIVE. Everything here is NEEDS SERVICE (D9 unbuilt).

- **Primary:** Add files.
- **First upload, once:** "Files you use are sent to the AI provider that runs the assistant (with your own key:
  your provider). Upload only material you're allowed to use. [Got it]" (EW S12; rights).
- **Seen in ▸:** one line per (agent, question, pages, date): "Planner read pages 3-4 for *Bilinearity Orthonormal
  basis* on 30 Sep · the Author was given the same pages in Build 1."
- **⋯:** Make a question from this… (S7 with the file attached) · Rename · Delete.
- **Delete:** "Delete *Chapter 2 - Systems.pdf*? Questions already made from it don't change. The assistant won't see
  it again. [Delete] [Cancel]".
- **Empty:** "No materials yet. Add the notes or exercise sheets you teach from, and ask: 'make a question from
  exercise 3 of Chapter 2'. [Add files]".
- **The safety line** is true only with the code gate (C9).

#### S16. Settings

Left list (tablet: a list that opens each section full width): **AI access · Assistant · Question defaults ·
Banks · Moodle · Workspace · Language · Account**. Every setting saves on change with a quiet "Saved" tick.

```
| AI access                                                                                                         |
| ┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐      |
| │ Anthropic (Claude)   "School account" · added 3 Oct · worked today          [ Test ] [ Replace ] [ ⋯ ]  │      |
| │ xAI (Grok)           added 3 Oct · ⚠ refused yesterday                       [ Test ] [ Replace ] [ ⋯ ]  │      |
| └─────────────────────────────────────────────────────────────────────────────────────────────────────────┘      |
| [ + Add a key ]   Keys are encrypted. Once saved, a key is never shown again, here or anywhere.                   |
|                                                                                                                   |
| Assistant                                                                                                         |
| ◉ Recommended   tested by us; uses only the services you have keys for                                            |
| ○ More careful  slower, costs more; for long multi-part questions                                                 |
| ○ Cheaper       faster, costs less; fine for short questions                                                       |
| ▸ Advanced: model and thinking effort for each part of the assistant                                              |
|     Concierge (your bank)          [ Grok 4.6 ▾ ]           effort [ low ▾ ]                                      |
|     Planner (plans and reviews)    [ Grok 4.6 ▾ ]           effort [ medium ▾ ]                                   |
|     Author (writes the question)   [ Grok 4.6 ▾ ]           effort [ low ▾ ]    ☑ on                              |
|     Reference picker               [ Claude Haiku 4.5 ▾ ]   no effort setting                                     |
|     Anthropic: prompt caching      [ 1 hour ▾ ]   (only for Anthropic models)                                     |
|     [ Back to recommended ]                                                                                       |
```

- **AI access:** Add (S3's states) · Test ("✓ Works" / "✗ Refused today") · Replace ("The old key is deleted as soon
  as the new one works", E12) · Delete ("Delete your xAI key? Parts of the assistant set to Grok stop working until
  you add a key or choose another model. [Delete key]"; during a run: "A build is using this key. Delete after it
  finishes, or stop it first."). No key characters ever; an optional label you type (Q8). Metered variant: "AI
  access: included in your plan. ▸ Use my own keys instead".
- **Assistant:** presets as recipes resolved against the keys you hold; a model with no key shows "Needs an
  Anthropic key · [Add one]" (parity F3 without ".env"). Changes apply from the agent's next turn, also mid-run, and
  log a status line in *this* conversation (fixes parity finding 3). Which models the presets use is open (Q9).
- **Question defaults:** "Penalty for each wrong try: [0]" (house rule; changing it asks "Your default is 0. Change
  it anyway?"); "When a later part correctly uses a student's wrong earlier answer: ◉ full marks ○ half marks" (Q10);
  "New questions in: English + add a language".
- **Banks:** connected banks, default bank, layout shown in words ("ordinary" / "kept in step with Moodle by
  gitsync"), "When I save: ◉ Keep it as a draft until I add it to the bank (recommended, and needed when colleagues
  share the bank) ○ Add it straight away (only for banks only I use)". Disconnect: "This only disconnects it here;
  your bank on GitHub isn't touched."
- **Moodle:** your import page(s), with names for several courses; "How do I find it?".
- **Workspace:** Density (Comfortable / Compact) · Show technical names (off) · Thinking: open while it streams,
  then folded (default) / always folded · Theme: System / Light / Dark.
- **Language:** "This app in: English ▾" and "Preview multilingual questions in: English ▾" (separate: the proxy pins
  STACK's language, `ground_content.md` §2.7).
- **Account:** GitHub identity, sign out, delete account and data.

#### S17. Usage

```
| Usage · October 2026                                             [ This month ▾ ]   [ Download CSV ]            |
| ┌──────────────────────┐ ┌────────────────────────┐ ┌──────────────────────────────────────┐                     |
| │ Questions worked on  │ │ AI cost, estimated     │ │ Monthly limit                        │                     |
| │ 7                    │ │ $4.10 on your own keys │ │ $20 · pause the assistant at the     │                     |
| │                      │ │                        │ │ limit  [ Change ]                    │                     |
| └──────────────────────┘ └────────────────────────┘ └──────────────────────────────────────┘                     |
| By day  (one bar per day; the table below carries every number)                                                  |
| By question                                     By part of the assistant                                         |
|  Bilinearity Orthonormal basis     $1.90         Author $2.60 · Planner $1.10 · Concierge $0.25 · Reference $0.15 |
```

All amounts ILLUSTRATIVE.

- **BYOK:** "These are our estimates from the providers' price lists. Your provider's bill is the real figure."
  **Metered:** "This month so far $4.10 of $15.00 included · resets 1 Nov. Nothing is charged yet." (payments off).
- **Empty:** "Nothing used yet this month. Browsing, trying and editing by hand are never charged."
- **Limit reached:** never mid-reply; the run stops at the next step boundary (NEEDS SERVICE: a quota check at the
  Stop hook, `agents/run_control.py:70` per TF F11): "You've reached this month's limit. The assistant finished its
  step and stopped. Everything is kept as a draft. [Raise the limit] [Leave it]".
- **80 % warning:** a banner on the next page load between runs, never during one.
- **No cost on any other screen during a run** (standing rule). An end card has a quiet "See what this used →" link
  and no number.

#### S18. Shared pieces

- **Banners** under the top bar for blocking problems (offline, signed out, a key refused, the STACK engine down):
  one sentence, one button.
- **Toasts** bottom left, 6 s, polite to screen readers; stay until dismissed when they hold a button ("Saved",
  "Added to your bank as version 3", "Downloaded").
- **Inline errors** next to what failed, never only in a toast.
- **Confirm dialogs** only for destroying (Discard, Delete) or leaving a live Planner conversation ("Leave the
  Planner? The draft of *U07.02* stays, and you can come back. [Yes, leave] [Stay]", parity B8: the one
  confirmation of that feature).
- **Ctrl+K palette:**
  ```
  ┌──────────────────────────────────────────────────────────────────────────┐
  │ > effort                                                                 │
  │ Author: set thinking effort…         low · medium · high   now: low     │
  │ Planner: set thinking effort…        low · medium · high   now: medium  │
  │ Reference picker: Claude Haiku 4.5 takes no effort setting               │
  │ Assistant: back to recommended                                           │
  └──────────────────────────────────────────────────────────────────────────┘
  ```
  Effort levels come from each model's own list (`model_registry.effort_levels`, parity F2).

### 2.5 The flows, with every state

Each step lists its four states: **Empty / start**, **Working**, **Error, with a way out**, **Done**.

#### Flow 1. First visit

| Step | Screen | Empty / start | Working | Error, way out | Done |
|---|---|---|---|---|---|
| 1 Sign in | S1 | Welcome copy, one button | "Waiting for GitHub…" | Cancelled: "You didn't finish signing in on GitHub. Nothing was changed. [Try again]" · Unreachable: "[Try again]" + status page link | "Signed in as @handle" → step 2 |
| 2 Bank | S2 | Three cards, "Start a new, empty bank" chosen | "Creating *stack-questions*…" / "Looking inside *algebra-questions*… found 21 questions" | Name taken [Use it] [Choose another name] · read-only [Use it read-only] [Start my own instead] · App not given access [Choose on GitHub ↗] · creating refused [How ↗] · GitHub unreachable [Try again] | "Your bank is ready." (gitsync confirmed, compact XML noted) → step 3 |
| 3 AI access | S3 | BYOK: provider + key + key help · Metered: one sentence | "Testing with Anthropic…" | Refused · no credit · model not allowed ("The key works, but it can't use Claude Opus. Choose another model in Settings → Assistant.") · unreachable [Try again] [Save without testing] | "✓ Works. Saved and encrypted." → step 4 |
| 4 Ready | S4 | Summary | — | — | [Make my first question] → S7 · "Look around first" → S5 |

- **Skip paths:** "Try a sample bank first" → S5 read-only with the ribbon. "Skip for now" on AI access → browse, try,
  edit by hand and download work; wherever the assistant would start, the button reads "Add an AI key to start".
- **Coach marks, three at most, first visit only, each dismissible:** the + New question button ("Start here"), the
  assistant composer ("Nothing is charged until you send"), and the run pill's place ("When the assistant works,
  Stop is here").
- **Time (ESTIMATE):** ~3 min with a GitHub account and a key at hand; +3 min to create a GitHub account; +5 min
  to get a first provider key. Metered pricing removes the last.

#### Flow 2. Browse a bank and preview a question

| Step | Empty / start | Working | Error, way out | Done |
|---|---|---|---|---|
| Open Questions (S5) | Empty bank: "Your bank is empty… [+ New question] [Bring in a Moodle XML file]" | Skeleton rows, "Opening your bank…" | No access [Give access again ↗] · unreachable [Try again] | The list, filters, "Updated 2 min ago ↻" |
| Filter / search | All questions | instant (local) | "No question matches 'eigen'. [Clear search]" | Filtered list |
| Open a question (S6) | — | "Preparing the question…"; old render crossfades | Doesn't build: STACK's words + [Ask the assistant to fix it] [Edit it myself] · engine down [Try now] | Interactive question. **Nothing sent, billed or created.** The "Looking at" chip appears on the assistant composer. |
| Try it | Empty inputs | Validation under the box ~1 s after typing (STACK's debounce, `ground_content.md` §2.2) | Invalid syntax: STACK's own message under the box | Verdict + mark + feedback; Fill in correct answers; Start again |
| Variants | "Variant 1" | crossfade | — | `Variant 2 of 5 ▾` (deployed) or New variant; the number carries to the next question (parity E4) |
| Versions | "Version 2 of 2 · current" | "Reading the history…" | [Try again] | Older version shown with the amber bar; Compare in S13 |
| Teacher's view | collapsed | asked only when opened, cached per variant (parity E7) | "Couldn't ask STACK for the teacher's view. [Try again]" | Variant number, note, teacher's answers and marks; red line below full marks |

#### Flow 3. Ask the assistant for a new question (plan, build, review)

1. **Describe** (S7) → **Start planning**.
2. **Plan** (S8): the Planner asks only what is genuinely open, then shows the plan card. Build it, or type a change.
3. **Build** (S9): the build card fills in; Stop always there; Continue if a pause comes.
4. **Review** (S10): try the draft; confirm marks; Add to bank, Ask for changes, Keep as draft, Discard.
5. **Ask for changes** → Build 2 (road shows Build again, card titled "BUILD 2") → Review of Draft 2.
6. **Add to bank** → S6 with the question in the bank; primary **Download for Moodle**.

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Describe | Box with placeholder and ideas; button disabled "Describe the question first" | "Starting…" | No AI access → side sheet, text kept · a run already going → [Go to it] [Stop it and start] | → Plan |
| Plan | The teacher's first message | Pill "Planner is thinking"; live thinking; Send is Stop | Error card (flow 9); "The conversation so far is kept on this question's draft. [Try again]" | Plan card, **Build it** |
| Build | "The draft appears here once it passes STACK's tests" | Checklist; attempt n of 3; elapsed time; live thinking | STACK problem → next attempt (normal, not an error) · 3 failed attempts → the review in its "didn't pass" form · engine down → flow 9 | "✓ Passed STACK's tests" → draft appears, Planner reviews |
| Review | — | "Planner is reviewing the draft" + thinking | "No, fix it" → Add to bank blocked, Ask for changes primary · merge failed: "We couldn't add it to your bank: *reason*. Your draft is safe. [Try again]" | Added (receipt + toast) · Kept as draft ("Kept as a draft") · Discarded ("Discarded. Your bank wasn't changed.") |

**From an existing question** (S6 composer): the same flow starting at Plan. The first message carries the
"Looking at" chip's line (parity B5 selection note) and opens the question's draft; the composer said so before
sending.

**Stopped at any step:** the card ends "Stopped by you at 1:32. Nothing more runs or is billed. Anything saved
before stopping stays on this question's draft. [Carry on] [Start a new conversation]" ("Carry on" starts a new
sitting on the same question).

#### Flow 4. Edit by hand

1. On S6, **Edit it myself** → S11. The preview moves right and follows edits (live on by default; off shows
   **Update preview**, parity D10-D11).
2. Open a section; edit. The build chip says whether it builds; ⚠ Problems lists what doesn't, with Go to links (E11).
3. PRT: change a node in its row or open the row for Moodle's full node form; + Add node; Delete node; the tree
   redraws.
4. **Run question tests** runs the question's tests through STACK (parity D12).
5. Undo / Redo / per-section "Undo here" and "Back to last save" / "All back to last save" (parity D9).
6. **Save draft** (S12) → a draft version. **Add to bank** when ready.
7. **Done editing** → S6. With unsaved changes: "You have 2 unsaved changes. [Save draft] [Keep editing] [Throw them
   away]".

| State | What the teacher sees |
|---|---|
| Empty question | "This question has no content yet. Start with the question text, or ask the assistant for a first draft." |
| A section the form can't show | "This tree is written in a way the form can't show safely, so here it is as text. The preview still works." (parity D6 fallback) |
| Doesn't build | Chip "⚠ Doesn't build" + Problems list; the preview keeps the last edit that built, marked "Showing your last edit that built" |
| Tests running | "Running 6 question tests…" on the button |
| Tests disagree | "2 of 6 question tests got a different mark than expected. [Show]" → Question tests section opens at the first one |
| Read-only during a build of this question | Banner "The assistant is writing this question. You can edit when it finishes, or [Stop it]." |
| A newer draft arrives | "The assistant made a newer draft (Draft 4). You're editing Draft 3. Your unsaved edits stay until you load it. [Load Draft 4]" (parity D2) |
| Engine down | "We can't test with STACK right now. Your edits are kept, and Save draft still works." |
| Offline | "You're offline. Your edits are kept on this computer; Save draft waits for the connection." |

#### Flow 5. Save, add to bank, download

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Save draft | Greyed "Nothing to save" | "Saving…" (a save to GitHub can take seconds) | No permission: "Your GitHub account can read *Linear algebra* but not change it. [Download your version] [How to get access]" · unreachable: "Your changes are still here. [Try again] [Download your version]" · the draft moved on: [Load Draft 3] [Save mine on top] · several drafts: choose · assistant busy: "Save when the Planner is done" | "Saved · just now"; first time: the explainer; with a conversation open: your-edit card |
| Add to bank | Not offered without a draft | "Adding to your bank…" | A colleague added a newer version: [See what they changed] [Compare first] · merge refused by GitHub: reason in words + [Try again] | Receipt "Added to your bank as version 6"; road "In your bank"; primary Download |
| Download | — | "Preparing the file…" | Missing validation tag [Add it for me] · doesn't build [Ask the assistant to fix it] · several, some broken [Download the others] | Browser download; three steps; [Open my Moodle import page ↗]; road "Downloaded 3 Oct (v2)" |

#### Flow 6. Materials

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Add | "No materials yet… [Add files]" | "Uploading 3.1 of 4.8 MB [Cancel]" → "Reading… page 9 of 14" (the page can be left) | Too big: "Files up to 25 MB. Split it or add only the chapters you need." (limit ILLUSTRATIVE) · type: "We can't read .pages files. Export as PDF and add that." · no text: "This PDF looks like scanned pages. Add a text version or the LaTeX source." · password: "This file is password-protected." · failed: [Try again] [Remove] | "✓ Ready · 40 pages" |
| Use | 📎 in S7 or the composer → pick → a file chip on the message | "Still reading; you can send now and the assistant will wait for it" (ESTIMATE of the right behaviour) | "Exercise 3 wasn't found in this file. The Planner read the whole file and will ask which exercise you meant." | Reply carries "Read: Chapter 2 - Systems.pdf, pages 3-4"; Activity logs it |
| Audit | "Not used yet" | — | — | "Seen in" list per file: agent, question, pages, date |
| Delete | ⋯ → Delete | "Deleting…" | [Try again] | "Deleted." |

#### Flow 7. Settings

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Add / test / replace / delete a key | "No keys yet. [+ Add a key]" (metered: "included in your plan") | "Testing…" | as S3; delete during a run: "A build is using this key. [Stop it first] [Delete after it finishes]" | Row with provider, label, dates, status; never the key |
| Preset / Advanced | Recommended selected | instant | A model without a key: "Needs an xAI key · [Add one]" | "Saved" tick; mid-run: "Applies from the assistant's next step" and a status line in the conversation |
| Question defaults, Banks, Moodle, Workspace, Language | Defaults shown | instant | "Couldn't save your settings. [Try again]" | "Saved" tick |

#### Flow 8. Usage

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Open Usage | "Nothing used yet this month. Browsing, trying and editing by hand are never charged." | Skeleton tiles and bars | "We couldn't load your usage. [Try again]" | Tiles, by day / question / part of the assistant; CSV |
| Set a limit | "No limit" | instant | invalid amount: "Enter an amount in dollars, like 20." | "Saved"; the 80 % banner and the limit card as in S17 |

#### Flow 9. Errors and edge states

Every message: what happened, whether anything was lost, one way out; ▸ Technical details folded. Wording reuses
`describe_crash` (`ui/run_status.py:134-184`) without ".env" or "restart the app" (parity C12).

| Situation | Where | Copy | Way out | Today? |
|---|---|---|---|---|
| Key refused mid-run | Error card; pill red | "Anthropic refused your key, so the assistant stopped. Nothing was lost: the draft so far is saved." | [Replace the key] then [Carry on] | Crash text exists; per-user keys NEEDS SERVICE |
| Out of credit | Error card | "The account behind your xAI key is out of credit. Add credit on xAI's site, then carry on, or use another service for now." | [Open xAI ↗] [Use another service] | as above |
| Model not allowed | Error card | "Your key can't use Claude Opus. Choose another model for the Author." | [Choose a model] | as above |
| Provider busy | Inside the build card, amber, not an error | "The AI service is busy, so the assistant is waiting a moment and trying again." (`ui/run_status.py:81-82`) → if it persists: "The AI service is still too busy. Try again in a few minutes." | [Try again] | yes |
| Monthly limit reached | Error card + banner | S17 copy | [Raise the limit] [Leave it] | NEEDS SERVICE |
| STACK engine down, preview | Inline | "STACK, the question engine, isn't answering right now. Your questions are safe. We'll try again by ourselves." | [Try now] | proxy NEEDS SERVICE (D10) |
| STACK engine down, build | Build card row | "The assistant can't test its draft because STACK isn't answering. It stopped here; the draft is saved." | [Carry on when it's back] | Today a build crashes on this (EW F11); this copy matches today. A wait-and-retry is NEEDS SERVICE. |
| Save: no permission / unreachable / moved on | Save area | flow 5 | flow 5 | yes (as `SaveError`) |
| App access removed on GitHub | Banner | "[App] can no longer reach *Linear algebra*: its access was removed on GitHub." | [Give access again ↗] | NEEDS SERVICE (D7) |
| Run crashed | Error card | "Something went wrong inside the assistant, and it stopped. Everything saved before this stays in the draft." | [Carry on from here] [Start a new conversation] | yes |
| Reply cut off / empty | Error card | "The assistant's reply grew too long and was cut off. Trying again usually works; asking for a smaller change at a time helps." | [Try again] | yes |
| Network lost mid-run | Top banner; the panel dims slightly | "You're offline. The assistant keeps working on our side; you'll see everything when you're back." Stop reads "Stop needs a connection". Typed text stays in the composer. | automatic reconnect; [Try now] | push layer NEEDS SERVICE |
| Back online | Green banner, 4 s | "Back online. 14 new steps while you were away." (replay from the last `seq`, `agents/event_stream.py:118-183`) | — | stream exists; push NEEDS SERVICE |
| Page refreshed mid-run | — | Reopens on the same question and catches up: "Reconnected to your run on *U07.02* (Build 2)." | — | NEEDS SERVICE: run registry (D11; today a reload is a new session, parity G) |
| Server restarted mid-run | Error card | "Our server restarted while the assistant was working. Your draft up to the last save is kept." | [Pick up where it stopped] (a new sitting on the same question) | NEEDS SERVICE |
| Two tabs, same run | Second tab's panel | "This conversation is open in another tab. You can watch here. To type or press Continue here, [Take over]." Stop and End work from both. | Take over → the other tab shows "Watching: taken over in another tab" | NEEDS SERVICE (E8: driver lock + `reply()` refusing when no prompt is open) |
| Two tabs, same question in the editor | Second tab | "This question is open for editing in another tab. To avoid two different drafts, edit in one place." | [Edit here instead] (the other tab turns read-only) · [Just look] | NEEDS SERVICE |
| Signed out | Modal | "You've been signed out. Sign in again to carry on; nothing on this page is lost." | [Continue with GitHub] (returns here; unsaved edits restored from this browser) | NEEDS SERVICE |
| A typed message starting with the internal navigation marker | invisible | sent as plain text, never parsed | — | NEEDS SERVICE (parity finding 5) |
| An agent wants to delete, rename or change the bank's current version | Safety card | "The Concierge wants to delete *U3.08* from your bank. [Delete it] [Don't]" | the teacher decides | NEEDS SERVICE (C9) |

### 2.6 Agent progress, minute by minute

The new-question run of flow 3 with P1. **Times are ESTIMATE** from measured figures: a model call's wall-clock is
median 13.4 s, p90 43.9 s, max 310 s over 539 real calls (`ground_single_user.md`:110); a STACK test of P1 takes
~0.2 s (`ground_content.md` §2.4). One failed attempt is the honest common case.

| Clock | What runs (code) | Run pill | Assistant panel | Question area |
|---|---|---|---|---|
| 0:00 | Teacher presses **Build it**; Planner `finalize_plan` | `● Planner is locking in the plan [■ Stop]` | "You: Build it." · live thinking under Planner · Send → Stop | slim strip "The draft appears here…" |
| 0:08 | `round_start` (outer, `planned_authoring.py:1225`) | `● Choosing reference sheets · 0:00` | "P: Locked in. Building now." · **BUILD 1** card pins above the composer | becomes the empty draft frame |
| 0:08-0:20 | reference picker `selecting` → `selected` | same | row "Choosing reference sheets" → "✓ Chose 3 reference sheets · Show" | — |
| 0:20-1:10 | Author `proposing`, attempt 1 (`authoring_loop.py:298`) | `● Writing the draft · attempt 1 of 3 · 0:40` | row "Attempt 1 · writing the draft" + live thinking box (6 lines, pinned to newest) | — |
| 1:10 | `applying_edits`, `assembling`, STACK `checking` (< 1 s) | `● Testing with STACK` | rows under 400 ms appear already done; "Testing the draft with STACK…" | — |
| 1:11 | `check_failed` | `● Writing the draft · attempt 2 of 3` | "✗ STACK found a problem" + STACK's words quoted; next row starts by itself | — |
| 1:11-1:50 | Author attempt 2 | `… attempt 2 of 3 · 1:42` | live thinking in the new row; attempt 1's folds to "▸ Thought for 52 s" | — |
| 1:51 | `check_passed` | `● Planner is reviewing the draft` | "✓ Passed STACK's tests (4 question tests)"; row "Planner reviews the draft" + thinking | **draft appears**, interactive, badge "Draft · the Planner is reviewing it" |
| 1:51-2:20 | Planner reviews | same | Planner's thinking streams | the teacher can already try it |
| 2:20 | Planner review message; run waits | `● Waiting for you [■ End]` | BUILD 1 collapses to "Build 1 · passed on attempt 2 · 2:12"; the **review** appears (S10); composer back | road → Review; focus rule E9 |
| ~2:45 | Teacher answers "No, fix it", sends Ask for changes | `● Planner is thinking [■ Stop]` | "Your decision: Ask for changes. The expanded form must get no marks." | — |
| ~2:50 | `round_start` (outer, Build 2); a `build_round_pause` only if a setting changed | pill as at 0:08 | **BUILD 2** card (or the pause card with Continue) | draft frame shows Draft 1 with "A new draft is being written" |
| ~2:50-4:00 | Author revises Draft 1 → STACK passes → Planner reviews | as above | usually one attempt | Draft 2 appears |
| ~4:00 | Review of Draft 2, nothing to confirm | `● Waiting for you [■ End]` | Add to bank primary; What changed shows the answer-test change | — |
| ~4:10 | Teacher presses **Add to bank**; Planner records APPROVE; merge | `● Adding to your bank` | "Your decision: Add to bank." | — |
| ~4:15 | `pr_merged` | pill disappears | receipt "Added to your bank as version 1 [Download for Moodle]" | road → In your bank; primary Download |

**Stop, at any moment.** One click, no confirmation (an accidental Stop costs a restart; a slow Stop costs money).
Every Stop control turns to "Stopping…"; when the current step is a STACK test or a save to the bank, its row says
"Stopping after this step" (those finish first, `agents/app_service.py:207-210`, checked); a model call stops at
its next streamed piece. After 10 s: "Still stopping: finishing a save to your bank" (TF F17: a hung git call would
hold this; it needs a timeout below the service). Then: "Stopped by you at 1:32…" (flow 3).

**End, while waiting.** The same button, labelled End, ends the conversation; `AgentRun.stop()` wakes a waiting run
(`agents/app_service.py:255-264`, checked). The end card follows.

**Thinking: visible, calm, in one place.** Live thinking shows only in the current build row or under the agent who
is replying, in a fixed-height box that follows the newest line (scrolling up pauses following; "↓ Newest"
returns). Finished thinking folds to "▸ Thought for 52 s" and opens in full (the dev UI cuts saved thinking at 800
characters, `ui/chat_panel.py:25`; the fold removes the need to cut; the live cap stays 20,000 characters,
`ui/chat_panel.py:120-170`). Screen readers hear "Author is thinking" once and "Author finished thinking, 52
seconds" once (2.8).

**Continue.** Only where the run emits `build_round_pause`; the composer is replaced by "Build 2 is waiting for you to
continue. [Continue]  [■ Stop]" (parity C7).

**Nothing about money** appears during a run (standing rule).

### 2.7 The Moodle-like editor, in detail

**Section order.** Moodle's STACK edit form order as best recalled, with question variables before question text
(as in Moodle and the dev UI, parity D4). **The exact Moodle order is UNVERIFIED** against STACK 4.11.1: check it
against a screenshot of Michele's Moodle edit form before the mockup is final.

| # | Section (Moodle's label) | Plain hint under the label | Collapsed summary line | In today's fields view? |
|---|---|---|---|---|
| 1 | General | name and default mark | "Question name · Default mark 1" | name yes; default mark UNVERIFIED |
| 2 | Question variables | random values and calculations, in Maxima (STACK's algebra language) | "18 lines · a random invertible 4×4 matrix" (first comment line) | yes |
| 3 | Question text | what students see | "it · en · 2 inputs" | yes |
| 4 | Specific feedback | where each tree's feedback appears; usually `[[feedback:…]]` tags | "2 feedback tags" | **no** (`agents/author_scope_check.py:157`, checked): NEEDS SERVICE; written explicitly since a28c53a (`agents/moodle_import_defaults.py:151-174`, checked) |
| 5 | General feedback | the worked solution students see after answering | first line | yes |
| 6 | Question note | tells random variants apart; must differ between variants | the note | yes |
| 7 | Input: ans1 (one per input) | an answer box | "Matrix · teacher's answer ta1" | yes |
| 8 | Potential response tree: prt_ans1 (one per tree) | how an answer is marked: a chain of tests, each true or false | "how ans1 is marked · 5 nodes · question value 1" | yes |
| 9 | Options | question-wide settings: simplify, assume positive, feedback messages, notation | "Simplify on · …" | **UNVERIFIED** (NEEDS SERVICE if not) |
| 10 | Multiple tries | penalty and hints | "Penalty 0" | penalty yes (XML); hints UNVERIFIED |
| 11 | Tags | for finding questions | tags | from XML |
| 12 | Question tests (6) | answers STACK tries every time, with the mark each should get | "6 of 6 as expected at last run" | yes |
| 13 | Deployed variants | the fixed random variants students get, if any | "5 deployed" / "none" | read-only list; editing NEEDS SERVICE |

Every section is collapsed by default with its summary line; **Question tests stay collapsed** until opened
(standing rule). "Jump to" links open and scroll to a section.

**PRT section.**
- Settings row: Question value · Auto-simplify · Feedback style (Moodle's four, `ui/prt_editor.py:55-56` per EW) ·
  ▸ Feedback variables (code field).
- **Tree** (SVG, above the table; collapsible "Hide the tree"): nodes numbered from 1; true edges solid green with
  "T", false edges dashed red with "F" (never colour alone); the score at each stop; the node being edited ringed;
  an unreachable node hatched with "⚠ Nothing leads to node 4" (`unreachable_nodes`, parity D6). Clicking a node
  opens its row.
- **Node table, one row per node:** `# · Answer test · SAns · TAns · If true (mod score · next) · If false (mod
  score · next) · Feedback (T/F markers)`. SAns shows the input name when the file omits it.
- **An open row** is Moodle's node form, in Moodle's order, each label with its hint:
  - Answer test [AlgEquiv ▾] (Moodle's 41, in Moodle's order, `ui/prt_editor.py:39-54`) · "how the two are compared
    (AlgEquiv = mathematically the same)"
  - SAns · "what is compared, usually the student's answer" · TAns · "what it is compared with"
  - Test options · Quiet [No ▾] · Node description
  - **If true:** Mod [= ▾] Score [0.5] Penalty [0] Next [stop ▾] Answer note `prt_ans1-3-T` (automatic, greyed)
    Feedback [code field, it│en]
  - **If false:** the same
  - Penalty shows **0**, never "default" (house rule; fixes the dev UI placeholder, parity D6).
  - [Delete node 3]: "Branches that went to node 3 will stop there instead." The last node can't be deleted: "A
    tree needs at least one node: delete the tree instead."
- **+ Add node:** a copy of the last node's comparison, unconnected, hatched in the tree until a Next points to it
  (today's `add_node`, parity D6).
- **Delete this tree…:** a confirm tick: "Delete prt_ans1 and its 5 nodes? Its [[feedback:prt_ans1]] tag stays in
  the question text until you remove it."

**Inputs and Question tests** use the keyed forms: each key a fixed label, its value editable, Moodle's dropdown
values for TYPE, ANSWERTEST, INSERTSTARS, SYNTAXATTRIBUTE, SHOWVALIDATION, STACK's default as help, "+ Add a
setting" for missing keys (parity D7). Typing `[[input:ans2]]` in the question text adds "Input: ans2" with "Added
an answer box ans2, as Moodle does. Change its type below." (parity D8).

**Code fields** (variables, text, feedback): a real code editor with colours for `[[…]]`, `\( \)`, `{@…@}` and HTML
(parity D5), line numbers in Compact density, and a language switch (it│en) for `[[lang]]` blocks.

**Status, always in the header:** build chip `✓ Builds` / `⚠ Doesn't build` / `◌ Testing…` / `STACK isn't answering`;
`⚠ 1 problem ▾` opens the Problems list ("Node 4 → Next points to node 7, which doesn't exist. [Go to node 4]";
"Question note doesn't change between variants. [Go there]"). **Run question tests** fills the Question tests
section with ✓ / ✗ per test.

**Undo:** Ctrl+Z / Ctrl+Shift+Z across the question in change order; per section "Undo here" and "Back to last
save"; header "All back to last save"; "2 changes since last save ▾" lists them (parity D9).

**Compact density** (Settings → Workspace): 28 px rows and 14 px text, so a 5-node table and its tree fit with the
preview at 1440 px.

**NEEDS SERVICE for the editor:** a server editor model or a TypeScript port of `ui/prt_editor.py` and
`ui/keyed_section_editor.py` (porting risks drift from the parser the Author uses; serving parse/format keeps one
parser, parity §3 item 17); endpoints to build an edit's XML, run question tests and export; the sections not in
the fields view (Specific feedback, Options, Multiple tries hints, Deployed variants).

### 2.8 Accessibility essentials (WCAG 2.1 AA)

- **Keyboard:** everything by Tab in reading order; skip links "Skip to the question", "Skip to the assistant";
  Stop is the first focusable element after the top bar's places while a run works; Ctrl+. and Alt+J as in 2.2;
  Enter in the composer is a newline, Ctrl+Enter sends. The node table is the primary way to read and edit a PRT;
  the tree is `role="img"` with a text summary ("5 nodes. Node 1: if true, score 1, stop; if false, go to node
  2…") plus click-to-open for pointer users.
- **Live regions:** one polite `status` region announces step changes only, throttled to one per 5 s, skipping
  rows under 1 s ("Testing with STACK. STACK found a problem. Attempt 2 of 3 started."). Streaming thinking and
  replies are `aria-live="off"`; a finished agent message is announced once ("Planner replied", first sentence).
  Errors use `role="alert"` once. Toasts are polite.
- **Focus:** never stolen while someone types; moved to the review heading only under E9's rule; dialogs trap focus
  and return it.
- **Contrast:** measured for the token set in 3.1 (all text pairs ≥ 4.5:1, UI edges ≥ 3:1, both themes). Every
  status badge carries a word.
- **Reflow:** 200 % zoom → tablet layout; 400 % (320 CSS px) → single column, the node table scrolls in its own box.
- **No time limits;** a paused or waiting run waits indefinitely.
- **The STACK preview:** iframes titled ("Question: Factorise a monic quadratic"); MathJax's assistive MathML on;
  STACK's own widgets (matrix, Parsons, JSXGraph) keep STACK's accessibility, UNVERIFIED (Parsons offers
  double-click, per its own copy). `lang` on rendered `[[lang]]` blocks is UNVERIFIED.
- **Motion:** pulse on the pill's dot, card rise, preview crossfade; all off under `prefers-reduced-motion`.

---
## 3. Design-system seed

### 3.1 Colour roles

One accent (deep teal) for the single primary action, links and focus; status colours only with a word. Contrast
ratios were **computed** with the WCAG 2.1 formula (`contrast_check.py` in this folder) for every pair listed;
they are not yet checked on real rendered pages.

| Role | Light | Dark | Used for | Measured contrast |
|---|---|---|---|---|
| `bg` | `#FAF9F6` warm paper | `#14171B` | page | — |
| `surface` | `#FFFFFF` | `#1C2026` | cards, panels, dialogs | — |
| `sunken` | `#F2F0EB` | `#101316` | code fields, the road bar, table headers | — |
| `text` | `#1B2430` ink | `#E8E6E1` | body text | 14.87 / 15.65 light; 14.41 / 13.11 dark (on bg / surface) |
| `muted` | `#555D6B` | `#A3A9B2` | hints, summary lines, timestamps | ≥ 5.83 light; ≥ 6.91 dark |
| `border` | `#DDD9D0` | `#2E343C` | hairlines (decorative) | — |
| `border-strong` | `#8A857A` | `#6B7480` | input and control edges | 3.49-3.67 light; 3.45-3.80 dark (≥ 3:1 needed) |
| `accent` | `#0F6E6E` | `#4FB3B0` | primary button fill, links, focus ring, active road step | 5.74-6.04 light; 6.55-7.20 dark |
| `on-accent` | `#FFFFFF` | `#0B1F1F` | text on the primary button | 6.04 light; 6.84 dark |
| `success` / `success-bg` | `#27704A` / `#E7F3EC` | `#5CC08A` / `#16301F` | In bank, Correct, ✓ Builds, true edges | 5.26 light; 6.34 dark |
| `warning` / `warning-bg` | `#8A5A00` / `#FBF0DC` | `#E0A93B` / `#33270F` | Partially correct, older version, waiting for you, provider busy | 5.25 light; 6.89 dark |
| `danger` / `danger-bg` | `#B3261E` / `#FBE7E5` | `#F2867E` / `#3A1A18` | Incorrect, doesn't build, errors, Stop's outline, false edges | 5.50 light; 6.33 dark |
| `draft` / `draft-bg` | `#2F5FB3` / `#E6EEFA` | `#8AB0F0` / `#172440` | Draft, New | 5.27 light; 7.01 dark |
| `unsaved` / `unsaved-bg` | `#6E4BB5` / `#EFE9FA` | `#B79CF0` / `#271E3D` | Your unsaved edit | 5.31 light; 6.74 dark |

Status colours keep the dev UI's badge meanings (parity E6). Agent monograms (C, P, A) are ink on `sunken` with a
2 px ring: Concierge amber (`warning`), Planner indigo (`draft`), Author teal (`accent`); the name is always written
beside them. Dark mode is defined for every token; the theme follows the system unless set in Workspace.

### 3.2 Type scale

Fonts: **Inter** for UI and messages, with **Noto Sans** as the fallback for scripts Inter lacks (a worldwide
audience); **JetBrains Mono** for code fields; maths in MathJax at text size, as STACK renders it. All from Google
Fonts. (Inter vs Source Sans 3 is a taste call; both work.)

| Token | Size / line height | Weight | Use |
|---|---|---|---|
| `display` | 28 / 36 | 600 | setup headings only |
| `h1` | 22 / 30 | 600 | page and question titles |
| `h2` | 18 / 26 | 600 | card titles, dialog titles |
| `h3` | 16 / 24 | 600 | editor section titles |
| `body` | 16 / 24 | 400 | everything readable (comfortable) |
| `body-compact` | 14 / 20 | 400 | editor and tables in Compact density |
| `small` | 14 / 20 | 400 | hints, captions under composers |
| `eyebrow` | 12 / 16, uppercase, +0.06em tracking | 600 | card kinds (PLAN, BUILD 2, REVIEW) and panel labels (TRY IT AS A STUDENT); nothing else in capitals |
| `code` | 13.5 / 20 | 400 mono | code fields, technical names |
| `numeric` | tabular figures | — | marks, elapsed time, usage |

Sentence case everywhere. Max line length ~72 characters in conversation text.

### 3.3 Spacing, shape, elevation, motion

- **Spacing scale (4 px base):** 2 · 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64. Gaps between cards 16; inside cards 16-24;
  page side gutter 16 (< 800 px) / 24 (desktop).
- **Sizes:** top bar 56 · road bar 40 · rows 40 comfortable / 28 compact · touch and click targets ≥ 24 × 24 even in
  Compact · assistant panel 400-560 (draggable, 360 min) · content max 1440.
- **Radius:** 4 inputs and buttons · 8 cards and dialogs · 999 pills and badges.
- **Elevation:** hairline borders, no shadows on cards; a soft shadow only on popovers, sheets and dialogs.
- **Focus ring:** 2 px `accent` + 2 px offset, never removed.
- **Motion:** 150 ms ease-out for panels and sheets; 200 ms preview crossfade; card rise 120 ms; the pill's dot
  pulses at 1.6 s; nothing else moves. All off under `prefers-reduced-motion`.

### 3.4 Components and their states

| Component | Variants | States |
|---|---|---|
| **TopBar** | — | normal · offline (banner below) |
| **BankSwitcher** | plain name / menu | closed · open · loading · error |
| **RunPill** | — | hidden · working (activity + attempt + elapsed + Stop) · waiting (+ End) · review ready (badge) · stopping · still stopping · stopped-needs-you (red) · offline ("Stop needs a connection") |
| **StopButton** | pill / card header / composer | idle-hidden · enabled · pressed → Stopping… · disabled offline |
| **RoadBar** | 5 steps | each step: done · current · reachable link · not yet; "Downloaded {date}" |
| **Button** | primary (one per view) · secondary · quiet link · danger · danger-outline (Stop) | default · hover · focus · pressed · loading ("Saving…") · disabled-with-reason (reason text beside it, never only a tooltip) |
| **StatusBadge** | In bank · Draft · New · Older version · Your unsaved edit · Read-only | always word + colour |
| **QuestionRow** | with/without checkbox | default · hover · selected · has draft · new draft · loading skeleton |
| **BulkBar** | — | hidden · n selected · working ("Testing 2 of 5…") · results |
| **StudentPreview** | single / with variant menu / with language menu | loading (crossfade) · interactive · validating · graded (Correct / Partially correct / Incorrect + mark) · doesn't build · engine down · read-only during build |
| **TeacherView** | — | collapsed · loading · shown · below-full-marks warning |
| **AssistantPanel** | bank (Concierge) / question (Planner) | empty · conversation · working · waiting · watching (another tab drives) · offline |
| **Composer** | normal · locked-with-reason · Continue bar | empty · typing · with Looking-at chip · with file chip · sending · Send→Stop |
| **Cards** | Message (agent/you) · Thinking · Handoff · StatusLine · Plan · Build · Pause · Review · YourEdit · Receipt · Safety · Error · End · FileChip | live · done · quiet (superseded) · pinned (Build) |
| **ThinkingBox** | inline / in a build row | live (following) · live (paused by scroll, "↓ Newest") · folded ("Thought for 52 s") · expanded |
| **BuildCard** step row | — | pending ○ · current ● (with ThinkingBox) · done ✓ · failed ✗ (quoted error) · "Stopping after this step" |
| **MarkCard** (review) | normal · input-refused | unanswered · Yes (intended) · No (bug → change request) |
| **DecisionBar** | normal · failed build | Add to bank enabled / disabled-with-reason; Ask for changes primary after a "No" |
| **DiffView** | section diff / raw XML | loading · no changes · changes (+/− markers, not colour alone) |
| **EditorSection** | — | collapsed with summary · open · changed (dot) · read-only · problem (⚠) |
| **CodeField** | CAS / CASText / HTML, it│en switch | default · focus · error line · read-only |
| **KeyedForm** row | — | value · default (help shows STACK's default) · removed · "(as written)" unknown value |
| **PrtEditor**: Settings row · PrtTree · NodeTable · NodeRow · BranchPair | — | node row collapsed · open · being edited · unreachable · last node (delete disabled) |
| **BuildChip** + **ProblemsList** | — | builds · doesn't build · testing · tests pass n of n · tests disagree · engine down |
| **Dialog / Sheet** | confirm (destroy or leave) · save choice · download · first-save explainer | open · working · error |
| **Toast** | plain / with action | shown · dismissed |
| **Banner** | info · warning · error · success | shown · dismissed |
| **SetupStepper** | 4 steps | each: done · current · to do |
| **KeyRow** | — | works · refused · untested · testing · being replaced |
| **PresetPicker** + **AgentModelRow** | — | preset · custom · needs a key |
| **MaterialRow** | — | uploading · reading · ready · no text · failed · deleting |
| **UsageTiles / DayBars / BreakdownTable** | BYOK estimated / metered | empty · loading · data · error (charts follow the dataviz method when built; the table carries every number) |
| **CommandPalette** | — | closed · open · no results |
| **EmptyState** | — | one sentence + one action |

---

## 4. Glossary: plain words for technical terms

The "?" drawer shows this table ("Words used here"), so the mapping is never hidden. The right-hand column appears
on screen only with **Show technical names** on, in small grey monospace.

| Technical term | Word on screen | What we tell the teacher | Where the technical word may appear |
|---|---|---|---|
| Git repository | **bank** ("your bank") | "Keeps all your STACK questions and every version of each, in your own space on GitHub (or Forgejo). Not Moodle's question bank: you move questions into Moodle by downloading them." | Show on GitHub link; technical names |
| main branch / current file | **in your bank**, **current version** | "The version colleagues and downloads get." | technical names |
| commit | **version** (history) / **saved** | "A saved state of a question. Every one is kept." | technical names; Compare |
| branch + pull request | **draft** | "Changes not in your bank yet. Colleagues still get the current version." | first-save explainer fold; technical names |
| commit on the draft branch | **Save draft** | — | — |
| merge to main | **Add to bank** | "Makes this draft the current version." | technical names |
| issue | (never shown; never created unless asked) | — | — |
| Planner decision APPROVE / REJECT / PAUSE / ABANDON | **Add to bank / Ask for changes / Keep as draft for later / Discard this draft** | — | Activity log |
| PRT | **Potential response tree** (editor); **how it's marked** (plan, review) | "How an answer is marked: a chain of tests, each true or false, ending in a score and feedback." | editor titles, `prt_ans1` names |
| PRT node | **Node** | "One test in the tree." | editor |
| answer test (AlgEquiv, FacForm…) | **Answer test** + hint | "How two things are compared (AlgEquiv = mathematically the same)." | editor |
| SAns / TAns | **SAns / TAns** + hint | "What is compared, usually the student's answer / what it's compared with." | editor |
| answer note (`prt_ans1-3-T`) | **Answer note** (automatic) | "STACK's label for where an answer ended up." | editor; Question tests |
| qtest | **question test** | "An answer STACK tries every time, with the mark it should get." | editor; Question tests tab |
| qtest observation + verdict intended / bug | **mark to confirm**: "Yes, keep it" / "No, fix it" | "A test answer whose mark wasn't what was planned." | — |
| seed | **variant number** | — | Teacher's view |
| random variant / deployed variant | **variant** ("Variant 2 of 5"); **deployed variants** in the editor | "Each variant has its own random numbers." Never called a version. | editor; preview |
| input | **Input** (editor) / **answer box** (plain screens) | "Where the student types or chooses." | editor |
| question variables | **Question variables** | "Random values and calculations, written in Maxima, the algebra language STACK uses." | editor |
| Maxima / CAS | **Maxima** only in the editor hint above | — | editor hint |
| CASText `{@…@}` | (not named) | — | code field colours |
| feedback variables | **Feedback variables** | "Calculations made from the student's answer before the tests." | editor |
| general feedback | **worked solution** (plain) / **General feedback** (editor) | "What students see after answering." | editor |
| specific feedback | **Specific feedback** | "Where each tree's feedback appears." | editor |
| question note | **Question note** | "Tells random variants apart." | editor; Teacher's view |
| penalty | **penalty for each wrong try** (default 0) | — | editor; Question defaults |
| follow-through | "a later part that correctly uses a wrong earlier answer" | — | Question defaults |
| validation | "STACK shows how it read the answer" | — | preview |
| STACK-API | **STACK** ("the question engine") | — | errors; Activity |
| import-safe / expanded XML | **the full form** | "Every setting written out, so Moodle can't fill anything in with its own defaults." | download dialog |
| compact XML | **a short form** | "Moodle may import it wrongly." | bank check |
| Moodle XML file | **file for Moodle** | — | download |
| gitsync layout | "kept in step with Moodle by gitsync" | — | bank settings |
| Concierge | **Concierge** · "finds your way around your bank" | — | everywhere, with its role |
| Planner | **Planner** · "plans the question with you and reviews every draft" | — | everywhere |
| Author | **Author** · "writes the question" | — | build card, Activity, settings |
| Retriever | **reference picker** | "Chooses the STACK reference sheets the Author reads." | Activity, settings |
| sitting / `AgentRun` | **conversation** | — | — |
| outer plan-build-review round | **Build 2** | — | build card |
| authoring round (cap 3) | **attempt 2 of 3** | — | build card, pill |
| model | **model** (Advanced only) | — | settings, popover |
| effort | **thinking effort** (Advanced only) | "How long a part of the assistant thinks: more is slower and costs more." | settings, popover |
| tokens, cache TTL | (never on normal screens) "prompt caching" in Advanced only | — | Advanced |
| API key | **AI key** | "A password that lets [App] use your account with an AI provider." | settings |
| BYOK / metered | "your own AI key" / "AI included in your plan" | — | setup, settings, usage |
| uploads (D9) | **materials** | — | — |

Words that never appear on a normal screen: branch, commit, PR, merge, push, repo, issue, seed, qtest, CAS,
worktree, token, TTL. With "Show technical names" on they appear beside the plain word, never instead of it.

---

## 5. Open UI questions only Michele can answer

Each has a recommendation; the mockup draws the recommended answer.

| # | Question | Recommendation | Why |
|---|---|---|---|
| **Q1** | **How does a review click reach the Planner?** (a) as visible words the Planner reads (works today), or (b) a structured decision the server validates. | **(b), with the words still shown.** The click sends `{decision, verdicts, feedback, keep_draft}` to a server endpoint that checks the APPROVE rule itself, then instructs the Planner, and refuses a `submit_review_decision` that doesn't match. The Planner still writes the final description. Never through the reply text or a marker. | (a) costs a model call per click and can be misread (all judges); the reply channel is spoofable (parity finding 5). The checklist's "Add to bank disabled until every mark is confirmed" is only deterministic under (b). Today's rule "a decision exists only through that call" (`agents/planner.py:590-592` per CC) survives: the call still happens, it is just checked. |
| **Q2** | Start the Planner directly on a new question from "Start planning", skipping the Concierge turn? | **Yes.** | Saves a billed turn and a confusing hand-over on the newcomer's first run (TF F1; TODO.md:58 lists it for co-design). |
| **Q3** | May a person **Add to bank** a hand edit without a Planner review? | **Yes, for anyone with write access, with the confirm dialog showing the changes and the last question-test result.** "Add it straight away" only on banks marked "only I use this". | A teacher fixing a typo shouldn't need an agent. Needs a code-gated human merge (TF F3, CC flag 3, EW F4). |
| **Q4** | Keep the word **"bank"** although Moodle also has a "question bank"? | **Keep it**, with the one-line difference on first sight and in the glossary. Alternative: "collection". | It is already the project's word, and the download step makes the difference concrete. |
| **Q5** | **"Variant"** (Moodle's) or **"Example"** (TF) for a random question's numbers? | **"Variant"**, with the hint "each variant has its own random numbers". | Matches Moodle's "Question variant" and the editor's "Deployed variants"; "version" stays reserved for history. |
| **Q6** | While the run waits for you, should the pill show **End** (same button, same place as Stop)? | **Yes.** | Keeps "Stop always available" literally; "Stop" over nothing running reads oddly (judges 1, 3). |
| **Q7** | Is the question page's **assistant panel open by default**? (Like TODO.md:27 for the dev UI.) | **Open on desktop, empty**; a bottom sheet on tablet. | Nothing is billed until Send, and the panel is where the next step lives. |
| **Q8** | Show a **key fingerprint** ("ends …7Qx")? | **No.** Provider, an optional label the user types, dates and status. | The strict reading of D8; a label solves "which key is this?" (CC flag 4, EW F7). |
| **Q9** | **Presets**: names and which models each uses, computed from the keys held. | **Recommended / More careful / Cheaper**, each a recipe per provider, measured on the reference questions before launch. | Today's recommended set needs two providers (`agents/agent_settings.py:225-235`, checked); a one-key user would fail at the Retriever. |
| **Q10** | Show the **house rules** to external users as editable "Question defaults" (penalty 0, follow-through full marks)? | **Yes**: penalty 0 fixed as the default (standing rule) but editable per question; follow-through as a default with full marks chosen. | Other teachers may differ; the assistant must read the user's defaults, not Michele's file. |
| **Q11** | While a build runs, may you **save other questions**? | **Not in v1**: Save shows "Save when the Planner is done" and edits are kept in the browser. Later: a per-question save lock. | `save_blocked` refuses every save while the sitting works (`agents/app_service.py:536-562`, checked); a per-question lock is service work. |
| **Q12** | The **sample bank**: which questions? | **Six import-safe, house-rule copies made from P1-P7** (minus U09.08 until its general feedback's `e1, e2, e3` is fixed). | The reference copies are compact, use penalty 0.1 and follow-through 0.5 (`ground_content.md` §1.4; TF F12). |
| **Q13** | **Bring in a Moodle XML file** in the first version? | **Yes, in the empty-bank state**, expanded to the full form on the way in. | A teacher's first wish is usually "my questions, here"; it also proves the import-safe guard. New work (TF F15). |
| **Q14** | Phones: read-only preview and Stop only? | **Yes, not a design target**, but the layout reflows to 320 px so nothing breaks. | Editing a PRT on a phone is not realistic; reflow is required for AA anyway. |

---

## 6. Flags

### 6.1 Problems with decided items, and model- or repo-agnostic risks

- **D7 (GitHub door), not reopened.** A teacher without a GitHub account must create one and install a GitHub App
  before the first question; that is the largest drop-off risk for this market (all judges). Whether a GitHub App
  can create a repository in a personal account is **UNVERIFIED** (S2 has a fallback). Forgejo keeps
  repo-agnosticism but does not lower the step.
- **Model-agnostic risk (D8).** Per-user keys exist only for Anthropic today (`agents/session.py:108-112`); every
  other provider's key comes from the server environment (`agents/backend_router.py:75-83`). Shipping BYOK
  "Anthropic first" would weaken model-agnosticism. And the recommended preset mixes Grok 4.6 with Claude Haiku
  4.5 (`agents/agent_settings.py:225-235`, checked), so a user with one key fails at the Retriever. Presets must be
  computed from the keys held (Q9). The "Other (OpenAI-compatible)" address needs an SSRF guard (CC flag 7c).
- **Repo-agnostic risk.** "GitHub" appears only on the sign-in and connect buttons, in the first-save fold and in the
  "Show on GitHub" link, which must come from the repo-host interface. Today's glossary says "a GitHub repository"
  (`ui/app.py:302`, parity A2) and must change. All git and `gh` work runs as the server's user today (parity §3
  item 27).
- **D9 (materials) is a prompt-injection path** to tools that write, delete and merge on the bank's main copy with
  only a prompt guard (`ground_single_user.md` B8). The S15 safety line is true only with the C9 code gate.
- **D10 (STACK proxy)** must pin STACK's language header; otherwise a German browser sees the Italian block of an
  it/en question (`ground_content.md` §2.7).
- **D11 (runs surviving refresh)** is the precondition for half of flow 9's rows; until it exists, a refresh is a new
  session and the old run's thread is left blocked (parity G).
- **Reply race (found by judge 3, re-read for this document):** `AgentRun.reply()` queues text with no `awaiting`
  check (`agents/app_service.py:266-278`, checked), unlike `send_navigation()` (`:285-297`, checked). With two tabs or
  a double click, a reply can be consumed by the next prompt, including the build-round pause. E8 needs the service
  to refuse a reply when no prompt is open.
- **Standing-rule tension, resolved:** Michele's "no Show as text switch" (2026-09-30) rules out EW's Source view and
  CC's per-section toggle; only the fallback for an unparseable section and a read-only raw diff remain. Please
  confirm the read-only raw diff in Compare is acceptable.

### 6.2 NEEDS SERVICE (what the service must add for this design)

1. Per-provider BYOK, encrypted, never returned (D8); presets from the keys held.
2. A run registry per user with reattach from a `seq`; persisted events (D11).
3. A push layer (SSE or WebSocket) over `wait_for_news` + `events_after`, with a synthetic live-thinking update when
   `live_version` moves (parity §3 item 2).
4. A server-validated structured review decision (Q1).
5. A direct "Planner on a new question with this brief" entry (Q2).
6. A code-gated human "Add to bank" (merge) and revert (Q3).
7. `reply()` refusing to queue when no prompt is open; a driver lock per run; rejecting a typed navigation marker.
8. A safety gate pausing agent tool calls that delete, rename or change the bank's current version (C9).
9. A plain-words error category on the ERROR event (today a string, parity §3 item 5).
10. The STACK proxy (render, validate, grade) with the language header pinned (D10); a public grade call for the
    Teacher's view.
11. Editor endpoints: fields ↔ XML, run question tests, export bytes; the PRT and keyed-form models (one parser).
12. Specific feedback, Options, hints and deployed variants in the editable model (outside the fields view today).
13. Section diff between two versions or drafts, in Moodle's terms; pre-download checks (validation tags).
14. Materials: upload, text extraction, retrieval, and logging which agent read which pages (D9).
15. Usage rows per user and a quota check at the Stop hook (TF F11).
16. A timeout on git subprocesses so Stop can always finish (TF F17); STACK-down wait-and-retry in a build (EW F11).

### 6.3 Not verified in this document

- Moodle's exact STACK edit-form section order and labels in STACK 4.11.1 (2.7): check against a screenshot.
- Which browser shortcuts a page can take over (Ctrl+K, Ctrl+., Ctrl+S, Alt+J) in each browser.
- All times in 2.6 (ESTIMATE from measured medians); all amounts, dates, version numbers, idnumbers, tags, file
  names of materials, and the "expanded form gets full marks" observation as a run (ILLUSTRATIVE; the AlgEquiv
  behaviour behind it is standard STACK).
- Whether one multi-question Moodle XML file imports cleanly in every Moodle version.
- Accessibility of STACK's own widgets; setting `lang` on rendered `[[lang]]` blocks.
- Contrast on real rendered pages (ratios in 3.1 are computed from the hex values only).
- Whether "Default mark", Options and hints are in today's fields view (2.7 table).
