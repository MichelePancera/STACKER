# The app's new map: the UI restructure (design, 2026-10-30, at `0b3115d`)

For Michele. This is one design, put together from two competing drafts (one written for a newcomer,
one written for modularity) and three audits: a reading of the code, a newcomer's walk through the
real web app on the stand-in server (9 jobs, 92 screenshots, nothing billed), and the list of your
standing decisions, then revised after a critic's review (what was turned down is at the end). The
drafts and audits are kept outside the repo. Nothing here is built yet. The five questions in §9 are
yours; everything else has a default chosen, with the reason.

The look stays the same (fonts, colours, the bridge mark). What changes is where things are, what they
are called, and what each screen offers next.

---

## 1. The problem in five lines

1. **Nowhere to start.** `/` drops you on the first bank's list, and no page says what waits for you or what comes next.
2. **The top bar mixes levels.** + New question sits beside Pipeline and Agents (two buttons for the same eight assistants). Quizzes, In progress and Issues are quiet links or tabs, and nothing says "Moodle".
3. **Most endings stop dead.** "Added to your bank", a finished batch, a saved quiz ("merged on GitHub", with no way to do it in the app), a stopped draft, "No plan yet".
4. **The worst newcomer moments:**
   - after Start planning, the Planner's message and Build it are hidden when the chat had opened on Past conversations;
   - the review asks "A student types `ans1='ev(expand(ta1), simp)'`… Is STACK's mark what you want?";
   - an empty hand-written question goes into the bank.
5. **One act, many names and places.** Add to bank / Merge into the bank / Merge. Download for Moodle exists only inside the editor. Model and effort can be set in three places. Each page's address is written in five to eight files that drift apart.

The walk's common thread: almost every serious finding is **a state with no designed way forward**.

---

## 2. The new map

### 2.1 The top bar (every page except the first-run Setup)

```
[mark] STACK authoring ALPHA  [Algebra bank v] | Questions  To do (2)  Moodle     [* Review ready | Finish later]  Chat  [+ New question]  |  Pipeline  ?  (gear)
 \_______________________ your work: three places _________________________/                                          \__ how the app works __/
```

**Your work: three places, always in sight.**

| Place | What it holds | Opens |
|---|---|---|
| **Questions** | Your bank: write, check and change questions; tick some to download them or make a quiz. | the bank's question list |
| **To do** (n) | What isn't finished: drafts not in your bank yet (**In progress**) and what people asked for (**Issues**). The number counts what waits **for you**. | In progress, with Issues as the second tab |
| **Moodle** | Getting it into your course: download questions (one, ticked, a category) and quizzes, with the link to your Moodle's import page. | the Moodle page (today's Quizzes page, grown) |

The third place is **the bank's destination**, one fixed slot: "Moodle" for every bank today. A bank for a
PreTeXt book would show "Book" in the same slot, so the bar never grows one place per destination
(the 2026-10-07 "Moodle optional"; §9 Q1).

**Beside them:** the run pill with Stop (while an assistant works or waits for you), **Chat** (show or hide
the dock), and **+ New question**, the only filled button in the bar.

**After a thin line, how the app works:** **Pipeline** (quiet, as you asked on 2026-10-23: always at the
top), **?** (the map of the app), and the gear (Settings, desktop only).

Rules for the bar:
- **The current place is underlined on every page.** The question, the editor, the AI page and your materials sit under Questions; an issue and a batch under To do; a quiz under Moodle; Rules and Instructions under Pipeline. So "where am I" always has an answer.
- **Outside a bank** (Pipeline, Settings), the three places and + New question use **the last bank you opened**. Today they fall back to the first bank.
- **The bank switcher keeps you in the same place**: To do in one bank → To do in the other.
- **Agents leaves the bar.** It becomes the Pipeline's "Instructions" tab.
- **The run pill's red End becomes a quiet "Finish later"**, which asks once, in words that fit who you are talking to: the Concierge, "End this chat? It stays in Past conversations."; the batch's assistant, "End this chat? The batch waits on its page."; the Planner on a draft, "End this conversation? The draft stays in To do, and you can carry on with the AI from there." Stop, while it works, stays red and asks nothing.
- The To do number is the "Waiting for you" list's length as last read (§2.2), less this tab's own conversation (the pill already shows that one). It makes no GitHub call of its own (lists read GitHub only when shown, 2026-10-28).

### 2.2 Home

**No new home page.** `/` opens your **last bank's Questions** page. On top of it, a **Waiting for you**
box appears only when something waits: at most three lines, then a link to the rest.

```
Waiting for you
  "Factorise a monic quadratic" is ready for your review         [Open it]
  Issue #12 "Say why a wrong answer is wrong" is yours, not started   [Start working on this…]
  Quiz "Algebra warm-up" is a draft, not in your bank yet         [Finish it]
                                                      All in To do (5) ->
```

What counts as waiting, in this order:
1. This tab's AI question has a plan or a review ready → **Open it**.
2. A batch has plans to approve, or is paused → **Open the batch**.
3. Your draft is not in the bank yet → **See it**; when it holds only a plan → **Carry on with the AI**.
4. An issue assigned to you has no draft yet → **Start working on this…**, which opens the issue with its Start dialog (it never makes a draft from home in one click).
5. Your quiz draft → **Finish it**.
6. (Later, issue #28) "{k} questions changed since review" → **See them**.

Drafts and issues are GitHub reads that today happen only on their own tabs, so the box is drawn **after the
list and never holds it up**: lines from what is on this computer (this tab's chat, the batch files) show at
once, and the draft and issue lines join when their read returns, through the same 5-second store To do uses.
It never shows costs. "Yours" means you are assigned or you opened the draft.

**An empty bank** shows a start card instead of the list:
> **Your bank has no questions yet.**
> [Write it with the AI] (filled when you have an AI key) [Write it myself]
> or tell the chat what you need

The last line only puts the cursor in the chat; it writes nothing there, so the chat stays blank.

**First run (desktop):** Setup as today (GitHub → Bank → AI, optional → Ready), with no Help popup over it.
The **Ready** step shows the map in five lines (the same words as **?**), then **Write my first question**,
which opens the road you chose: with the AI if you gave a key, else Write it myself.

**First open on the web (no Setup):** the same map opens once as the **?** dialog, on the first bank page.

### 2.3 What is how far away

| Distance | Your work | How the app works |
|---|---|---|
| **Always on screen** | the three places, + New question, Chat, the run pill with Stop | Pipeline, ?, the gear |
| **One click** | a question, a quiz, an issue, a draft; New quiz, New issue; Download for Moodle; To do's two tabs; your materials; a page's "..." menu (its plan, versions, Move, Delete) | the Pipeline page and its tabs (Instructions, Reference pages, Rules); any Settings section |
| **Two clicks** | the editor, the plan, a batch, the quiz editor, an older version | one assistant's instruction parts; one reference page; the rules' order; "For all assistants" |
| **Folded in place** | question tests, PRT details, seeds; the review's Details (test and PRT names); the file path and "On GitHub" links | each Pipeline box's settings; "Differs from the default · Back to default" on anything a person changed |

### 2.4 Every current page and its fate

Every address keeps working. The only redirects: `/` goes to the last bank (it went to the first), and
`/settings/assistants` opens `/pipeline`.

| # | Page today (address) | Fate | Place · level | Why |
|---|---|---|---|---|
| P1 | Home `/` | **Stays an address**: the last bank used; first desktop run → Setup; no bank → "Add a bank" in plain words | — | Land where your work is; a dashboard would be one more page to keep fresh. |
| P2 | Setup `/setup/:step` | **Kept.** Ready shows the map; Write my first question follows your AI choice; no popup over it; a "needs the desktop app" state outside it; ALPHA stops stretching | — · basic | Code finding: the AI road was preselected even after "Without AI". |
| P3 | Bank list `/banks/:bank` | **Kept, now "Questions"**: Waiting box, start card, ticks bar with **Download for Moodle** and **Make a quiz from these**, "Draft open" is a link. Categories stay closed, as you asked (2026-10-08), but each closed row shows its count and its first two titles; a bank with one category opens it, without rendering its previews ahead. The head loses its tabs and its Rules/Quizzes links and gains **Your materials**; the repeated "In your bank" column goes, and a status slot (#28) takes it. | Questions · basic | It was already home; now it says what's next. |
| P4 | Question `/banks/:bank/questions/*` | **Kept**: Edit (filled), **Change with the AI**, **Download for Moodle**; "..." holds its plan, versions, Details, Move, Delete. A draft and a plan-only draft get their own states (§4). | Questions · basic | The calmest page; it lacked two ways forward. |
| P5 | Editor `/edit/*`, `/new/write` | **Kept as Moodle's form.** A blank form opens calm; Add to bank refuses an empty question; after Add, a Next bar; "Done editing" goes back where you came from | Questions · basic | Walk: an empty question went in; the form opened red. |
| P6 | Plan `/plan/*` | **Kept, behind the question's "..."**. "No plan yet" offers **Plan it with the AI**; a plan saved on a draft offers **Build it with the AI**; Done is the back link | Questions · basic | Two dead ends gone. |
| P7 | New question `/banks/:bank/new` | **Kept** (the direct road, no Concierge turn). Preselects the AI only with a key; the server checks the key too; a change mode for Change with the AI | Questions · basic | Code finding: no key check here. |
| P8 | Conversation `/banks/:bank/ai/:sitting` | **Kept, now "Writing with the AI"**: the question's name as title ("Changing: …" on a fix), its true origin, "Answer in the chat beside this page" when the Planner asks you something, Build it on the page, a Next bar at every ending, and its chat column always shows this conversation | Questions · basic | Walk: hidden Build it; "New:" on a fix. |
| P9 | In progress `/banks/:bank/drafts` | **Moves under To do** (first tab): Waiting first; buttons in words, not icons; quiz drafts get actions; "Pull request #N" becomes a small "On GitHub" link | To do · basic | One place for unfinished work. |
| P10 | Issues `/banks/:bank/requests` | **Moves under To do** (second tab). Each row offers the right start: Start working on this, Run as a batch (2+ sub-issues), or Open the batch. Yours first. | To do · basic | Keeps the manual way to write a first issue (2026-10-12). |
| P11 | Issue `/requests/:n` | **Kept**: its drafts open **as drafts**, with Add to bank; "request" becomes "issue"; a slot for #35's questions | To do · basic | The links opened the bank's version, not the draft. |
| P12 | Batch `/requests/:n/batch` | **Kept**: Run as a batch makes it in one click; when done, **Download all for Moodle** · Make a quiz from these | To do · basic, its controls folded | A double click, then a dead end. |
| P13a | Quizzes `/banks/:bank/quizzes` | **Becomes the Moodle page**: Download for Moodle (a category menu with "All questions", and a "Tick questions on Questions" link, not a second list) and the import link on top, then the quizzes | Moodle · basic | The teacher's last step gets a home. |
| P13b | Quiz `/quizzes/:quiz` | **Kept**: one filled button per state (a draft: **Add to bank**; in the bank: **Download for Moodle**, whose dialog then gives the two steps: import the questions, then build the quiz by the steps); file names folded | Moodle · basic | A quiz couldn't be finished in the app, and Moodle can't import a quiz, only its questions. |
| P14 | Quiz editor `/quizzes/:quiz/edit`, `/new-quiz` | **Kept as Moodle's form**: can start from ticked questions; the picker ticks several at once; Cancel goes back; the clipped table fixed | Moodle · basic | "Make a quiz from these" lands here. |
| P15 | Materials `/banks/:bank/materials` | **Kept under Questions**, same address: **Your materials** in the Questions head, on New question and in the chat's paperclip | Questions · basic | They are your notes and files; meeting them should not open the expert tabs. |
| P16 | Rules `/banks/:bank/rules` | **Moves under Pipeline** (a tab), reachable from any page; the empty "This issue" tab goes (its layer stays in "Which wins"); "Merge" becomes "Accept the change" | Pipeline · expert | My rules aren't per bank; one home for what the assistants follow. |
| P17 | Agents `/agents` | **Becomes Pipeline › Instructions.** The table shows on/off, model and effort **read-only** ("change it on the Pipeline"); each assistant gets its role line; Rules gets a real link | Pipeline · expert | Two buttons for the same eight assistants. |
| P17b | Documentation `/agents?agent=documentation` | **Its own tab, "Reference pages"** (same address) | Pipeline · expert | It was hidden at the end of a table. |
| P18 | Pipeline `/pipeline` | **Kept in the bar**, the area's front page, and **the one place** to change an assistant's on/off, model and effort. "For all assistants" (prompt caching, Back to recommended, batch limits) moves here, folded. A line says the arrows can't be changed yet. | Pipeline · expert | One editor per setting (#22, #27). |
| P19 | Settings `/settings/:section` | **Kept**, in three groups: **Basics** (AI keys, Banks, GitHub, Moodle), **Yours** (Display, Language), **For experts** (STACK, Reports, Question defaults, This computer). Assistants leaves the list; its address opens Pipeline. Settings › Moodle says where its link is used. | Settings | A newcomer sees four basics first, in one list. |
| P20 | Design `/design` | **Kept, unlisted** | developers | Not a teacher page. |
| P21 | Not found | kept | — | — |
| — | Help overview (dialog) | **Rewritten as the map** (#7), from the places' own one-line descriptions; opens once, never over Setup | — | It can't drift from the bar again. |

### 2.5 Cut outright

- The **Agents** button in the top bar.
- **Settings › Assistants** (its address opens Pipeline).
- The bank head's three tabs and its Rules and Quizzes links (their places are now in the bar; Materials stays there as **Your materials**).
- The bank list's **"In your bank" column**, which said the same on every row.
- Rules' empty **"This issue"** tab.
- The second **New chat** in the chat's "..." menu; the chat column's own Stop while the run pill shows one (it stays when the chat is in its own window).
- The batch page's second **Run it as a batch**; the quiz page's second filled button.
- **"From New question"** when it isn't true; file-path lines under titles (they fold into Details).

### 2.6 Words on screen: one name per act

| Today | New |
|---|---|
| Add to bank / Merge into the bank / Merge / "merged on GitHub" | **Add to bank** everywhere, drawn by one piece (`AddToBank`, §6.1); for the bank's rules, **Accept the change** (§9 Q2) |
| request (dialogs, toasts) | **issue** (finishes your 2026-10-23 rename) |
| Pull request #N, Draft #N | a small **On GitHub ↗** link, the number in its tooltip |
| Drafts (back label) / In progress (tab) | **In progress** |
| Agents (bar) / assistants (pages) | **Instructions** for the tab; "assistants" in sentences |
| snake_case titles, "New: factorise_monic_…" | the question's name; "New question" until it has one |
| Questions (Moodle XML) | **Download for Moodle** (a quiz's dialog then offers **Download the steps**) |
| Concierge / Planner / AI author, shown bare | the name **with its role line** from its `agent.json` ("Planner · plans the question with you and reviews every draft") |

---

## 3. Each job: the new path against today

Clicks are counted; typing isn't. "Today" comes from the walk, or from the code where the stand-in
couldn't show it. Add to bank now asks a second time only when it has something to say (it closes an
issue, someone else is on the draft, or there is a warning); where it does, the click is counted. That
rule lives in one piece, `AddToBank`, wherever the button appears.

| Job | New path | New | Today |
|---|---|---|---|
| **J1** A question with the AI, to a Moodle file | + New question → Start planning → *(answer the Planner in the chat; the page says "Answer in the chat beside this page" and puts the cursor there)* → **Build it** (on the page) → Yes (only if the review asks about a mark) → **Add to bank** → **Download for Moodle** | **6** | 10 (7 to the bank, then Open it → Edit → Download) |
| J1 through the chat | *(type)* → yes to the Concierge → **Open its page** (a link in the chat) → Build it → Add to bank → Download | 5 | the page was reachable only from the run pill |
| **J2** A question by hand, to a Moodle file | + New question → Write it myself (already picked without a key) → Open the form → *(type)* → **Add to bank** (it checks with STACK) → **Download for Moodle** | **5** | 11, plus 3 sections to open; an empty question went in |
| **J3** Fix a question after a reviewer's issue | To do → Issues → the issue → Start working on this → *(pick the question, if the issue doesn't name it yet)* → Start → Build it → Add to bank (says it closes the issue) → confirm → Next: **Back to issue #12** | **8–9** (5–6 from the Waiting box) | 4–6, then stuck: the conversation was hidden |
| J3 without an issue | the question → **Change with the AI** → *(describe)* → Start planning → Build it → Add to bank | **4** | not offered |
| **J4** A whole issue as a batch | To do → Issues → **Run as a batch** (on the row) → Start with N questions → Approve all plans → per question: Review it → Add to bank → at the end **Download all for Moodle** | **5 + 2 per question + 1** | 6 + 3 per question, then a dead end |
| **J5** A quiz, into Moodle | Questions: tick a category → **Make a quiz from these** → *(name)* Make the quiz → **Add to bank** → **Download for Moodle** (step 1: import it) → **Download the steps** (step 2), then build the quiz in Moodle by the steps | **6** | 10, and it couldn't be finished |
| **J6** Several questions into Moodle | tick a category or some questions → **Download for Moodle** → **Open your import page ↗** | **3** | impossible except through a quiz |
| J6 one question | *(category)* → the question → **Download for Moodle** | 2–3 | 4, through the editor; no import link |
| **J7** Find and check a question | the category (its row shows its first titles) → the question → Fill in correct answers → Check | 4 (3 on a one-category bank) | 4 |
| **J8** An assistant's model or effort | Pipeline → the box's model → pick | **3, one place** | 3, in two editable places and one read-only |
| J8 its instructions | Pipeline → the assistant's name → a part → Save | 4 | 4 |
| J8 the rules | Pipeline → Rules | **2, from any page** | 1–2, only from inside a bank |
| **J9** First run | Setup's 4 steps, no popup → Write my first question, on the road you chose | as asked | +1 (the popup covered step 1), and the AI road even after "Without AI" |

Every job can also be asked of the chat, and none depends on it: every action stays doable by hand or
through the assistants (2026-10-12).

---

## 4. "What's next" hints

### 4.1 The rule

**Every state of a basic page has its steps written as data, drawn by one piece (`NextSteps`), in two
forms.** A state that ends something shows a **Next bar**: "Done. *what happened*." followed by the next
steps, the first one filled. A state that ends nothing (the bank's version of a question, an issue not
started) shows the same kind of steps **in the page head**. So every button in a basic page's head or Next
bar is a verb from one list, and a new button can't slip in beside the list.
- A step that goes somewhere is a link built from the page list.
- A step that does something is drawn only when the page can do it, so there is never a button that does nothing.
- "Back to *where you came from*" names the real page ("Back to issue #12", "Back to the batch").
- The chat's endings use the same steps as the page, so "added to your bank" reads the same in both.
- Expert pages save in place and have no Next bar; only they may be marked "no ending".

Errors keep today's rule: say what was lost, in plain words, with one way out (Try again, or Back).

### 4.2 The main cases

| Page, state | It says | Filled button | Others |
|---|---|---|---|
| Questions, empty bank | "Your bank has no questions yet." | Write it with the AI (with a key) / Write it myself | the other road; "or tell the chat what you need" |
| Questions, some ticked | "3 ticked" | **Download for Moodle** | Make a quiz from these · Move to… · Delete… |
| Question, the bank's version | — | **Edit** | Change with the AI · Download for Moodle |
| Question, a draft is open | "A draft of this question is open." | **See the draft** | — |
| Question, the draft | "Draft · not in your bank yet" | **Add to bank** | Carry on with the AI · Edit |
| Question, a draft with only a plan | "Only the plan so far: the question isn't written yet." | **Carry on with the AI** | Write it myself · Its plan |
| New question, no AI key | "Writing with the AI needs an AI key." | Write it myself (selected) | Add an AI key (desktop) |
| Writing with the AI, the Planner is reading | "The Planner is reading your description…" | — (Stop is in the run pill) | — |
| Writing with the AI, the Planner asked you | "The Planner asked you something. Answer in the chat beside this page." The chat opens if hidden, with the cursor in its box. | — | — |
| Writing with the AI, plan ready | "The plan is ready. Reply in the chat to change it." | **Build it** | — |
| Writing with the AI, building | "The AI author is writing it. You can leave; it carries on." | — (Stop is in the run pill) | — |
| Writing with the AI, review | "Review ready: confirm 1 answer, then add it." | the Yes / No buttons, then **Add to bank** | Ask for changes · Keep as a draft · Edit by hand |
| Writing with the AI, added | "“Factorise a monic quadratic” is in your bank." | **Download for Moodle** | Open it in your bank · Write another · Back to issue #12 |
| Writing with the AI, kept or stopped | "The draft is kept." | **Carry on with the AI** | See the draft · Write another |
| Editor, blank | "Start with the question text and the model answer." (calm, not red) | — | — |
| Editor, empty or doesn't build | names the field as the form does ("Node 1"), in one line | Add to bank stays off, with the reason | — |
| Editor, added | "In your bank as version 2." | **Download for Moodle** | Back to *where you came from* · Write another |
| Plan, none | "This question has no plan (written by hand, or before plans)." | **Plan it with the AI** | Back |
| Plan, saved on a draft | "Saved on the draft." | **Build it with the AI** | See the draft |
| In progress, empty | "Nothing in progress. Drafts wait here until they're in your bank." | **New question** | — |
| Issues, empty | "No open issues. An issue is a note of what needs doing, for you or a colleague, kept with the bank on GitHub." | **New issue** | — |
| Issue, not started | — | **Start working on this** (**Run as a batch** with 2+ sub-issues) | — |
| Issue, started | — | **See the draft** | Add to bank |
| Batch, paused | — | **Resume** | Raise the cap |
| Batch, done | "Every question is in your bank." | **Download all for Moodle** | Make a quiz from these · Back to the issue |
| Quiz, a draft | "Draft · not in your bank yet" | **Add to bank** | Edit · Download for Moodle |
| Quiz, in the bank | — | **Download for Moodle** | Edit |
| After a question download | "Downloaded algebra.xml. In Moodle: Question bank › Import › Moodle XML, then this file." | **Open your import page ↗** | none set: "Set your import page" (Settings › Moodle) on the desktop; elsewhere only the plain line |
| After a quiz download | "Moodle can't import a quiz, only its questions. 1. Import this file: Question bank › Import › Moodle XML. 2. Build the quiz in Moodle by the steps." | step 2's **Download the steps** | step 1's Open your import page ↗ |

### 4.3 The road

The road bar (Plan → Build → Review → In your bank) stays for **making a question**:
- with the AI: Plan → Build → Review → In your bank; on a fix, "Plan the change" first;
- by hand: Write → Check with STACK → In your bank. Check is ticked only when a check really ran;
- "→ In Moodle" only on a bank Moodle syncs (gitsync);
- new: the question's draft page shows the road too, so "See where it stands" shows where it stands.

There is no road on Questions, To do or Moodle (they are places, not jobs), an issue (a discussion), a batch
(each row shows its own stage), a quiz (two states), or Download (one action). After "In your bank", the
Next bar carries Moodle; the road doesn't.

---

## 5. Experts: the second layer

**No mode, no switch** (decision 45, after "I'm not liking expert mode"). Expert things sit in one of three
places, each one step from where you are:

1. **Right of the line in the top bar:** Pipeline and the gear. A newcomer's road never needs them.
2. **The Pipeline area**, one frame with tabs: **Pipeline** (the boxes and arrows) · **Instructions** · **Reference pages** · **Rules**. A future piece (Checks, Examples, the app guide) is one more tab, not one more button in the bar. (Your materials stay with your questions: they are yours, not the app's workings.)
3. **Folded in place**, on the page it belongs to:

| Where | A newcomer sees | An expert unfolds |
|---|---|---|
| Question page | preview, Edit, Change with the AI, Download | "...": its plan, versions, Details (file path, idnumber, On GitHub), Move, Delete |
| Editor | Moodle's form, essentials open | question tests, PRT node details, seeds (folded, as Moodle does) |
| Writing with the AI | road, plan, preview, review in plain words | the build card's thinking, notes to the AI author, Edit the plan, the review's Details (test and PRT names) |
| To do | rows in words, Waiting first | On GitHub links, assignees, sub-issues, Stop working on it |
| Batch | stages, Approve all | Start now, Raise the cap, Hand back, Abandon (under "More") |
| Pipeline | boxes and arrows | each box's on/off, model, effort; "For all assistants" (folded) |
| Instructions | assistants with their role, a "your copy" mark | parts, Download/Upload, **Back to default** |
| Settings | Basics, Yours | For experts (the same list, under a heading) |

**One pattern for "yours against the default"** (#27, #13): a small mark, **"Your copy · differs from the
default · Back to default"**, used the same way on Pipeline boxes (against the recommended model),
instruction parts, reference pages and rules. A real side-by-side difference view comes later.

**What a newcomer never has to meet:** git words (branch, pull request, merge), models and effort, prompt
caching, running costs, instruction parts, the rules' order, STACK's internal names (seed, qtest, PRT names)
outside the editor, and any setting beyond GitHub, a bank and an optional AI key. All of it stays one step
away. A "Technical names" switch (decision 45's shape) is the later home for PRT, qtest and branch labels;
it is not built here.

---

## 6. How it is built so pieces can be changed alone

Today a page's address and name are written in five to eight files, and each page's endings are written
inside its own code. That is why the back link from a new quiz says "New question". The restructure makes
each page, each place in the bar and each next step a **piece with a default**, as issue #27 asks.

### 6.1 Three kinds of pieces

1. **The page list**, `webapp/web/src/shell/pages.json`: one entry per page with its address, its place, basic or expert, its name, its parent (for the back link), what the assistants call it and what the "Sees:" line calls it. It also lists the places (with their one-line description, which the **?** map and Setup's Ready step both read), each area's tabs, the roads, and the redirects. It holds no states.
2. **The next steps of each page**, `webapp/web/src/next/<page>.json`: the page's states, each with `ends` (true: a Next bar; false: steps in the page head), what it says, the filled button, the others. Only this file names a page's states, so each slice owns its own. The buttons come from one closed list of about 30 verbs, `next/actions.json` ("Download for Moodle", "Carry on with the AI", "Add to bank"…), so one act has one name everywhere. The files are found by `import.meta.glob`, so adding one touches no other file.
3. **Shared parts**, each in its own file: `NextSteps` (the head steps and the Next bar), `AddToBank` (the button, its one confirm rule, its busy and error states; used by the review card, the editor, a draft, a quiz draft and the batch), `MoodleDownload` (the button, the file, the import-page dialog, used in all five places), `WorkCard` (one waiting or in-progress line, used by the Waiting box and In progress), `AreaTabs` (the tabs of To do and Pipeline), `DefaultChip` (yours against the default).

What then changes alone:
- rename a place or a tab → one `label`;
- reorder the bar → one `order`;
- move Materials into the Pipeline area → its `place`;
- change what "Added to your bank" offers → one line in `next/conversation.json`;
- a new expert piece → one entry and its page.

**How this fits #27's layers.** Every field is marked **fixed** or **layerable**. Fixed are what code and
tests rely on: a page's id, address, `agent`, `screen` and road; a state's id and `ends`. Layerable are the
words and the arrangement: label, place, order, level, parent, description; what a state says and offers.
`pages.ts` merges an overlay by id that can change only layerable fields. The default stays bundled with the
pages, because the routes need it at once; its later home is `definitions/app/`, next to the assistants'
instructions and layered the same way (`agents/definitions.py`: the default, then a person's copy), when the
in-app editor comes. No overlay ships now. JSON also lets the Python tests read it, and the words are ready
for translation.

```json
// shell/pages.json, one page
{ "id": "conversation", "path": "/banks/:bank/ai/:sitting", "place": "questions", "level": "basic",
  "label": "Writing with the AI", "parent": "questions", "screen": "ai", "agent": "conversation", "road": "ai" }
```
```json
// next/conversation.json, two of its states
{ "planning_your_turn": { "ends": false, "say": "The Planner asked you something. Answer in the chat beside this page." },
  "added": { "ends": true, "say": "“{name}” is in your bank.", "primary": "download_for_moodle",
             "actions": ["open_in_bank", "write_another", "back_to_origin"] } }
```

### 6.2 Who reads the page list

`App.tsx` (one route per address: Instructions and Reference pages share `/agents`, the view chosen by
`?agent=`), the top bar, the To do and Pipeline tabs, the back links (`backTrail.ts`, which counts an area's
tabs as one page, as it does Settings' sections), the assistants' page addresses (`agentNavigation.ts`),
`useScreen` (it sends the page's place and name with what is on screen, so the "Sees:" line and the
assistants use the bar's words), the **?** map, and the tests. The assistants' own page names in
`agents/show_page_tool.py` don't change; a test ties them to the list.

In development builds, `hrefFor`, `NextSteps` and `useScreen` stop with an error on a page, state or verb
the lists don't have, so a slip TypeScript can't see shows the first time the page opens (the browser test
runs the development build).

### 6.3 Tests that keep the pieces tied (new `tests/test_page_registry.py`)

1. Page ids and addresses are unique; places, parents, tabs and redirects all name real pages; a `{param}` in a name exists in its address; every field is one the schema marks fixed or layerable.
2. The pages the assistants can open (`show_page`'s PAGES, less back/forward) are exactly the list's `agent` names, and every `case` in `agentNavigation.ts` is one of them.
3. Every page's `screen` is a kind `agents/app_service.py` words for the "Sees:" line, or one of the few it deliberately leaves silent.
4. **Every basic page has a way forward**: it has a `next/<page>.json`, and every state with `ends: true` has a filled button or at least one other step. Only expert pages may say "no ending".
5. Every verb is in `actions.json`; every literal `<NextSteps page=… state=…>` in the code exists (states worked out while the page runs are caught by the development check above).
6. Every road a page names exists.
7. **Retired words**: "Merge into the bank", a bare "Merge" button, "Pull request #" and an on-screen "request" appear nowhere in the pages' visible text or the `next/` files.

Tests 4 and 7 start switched off, since the slices fill the files and remove the old words; S7 switches them
on. `tests/test_show_page_tool.py`'s quiz-address test reads `pages.json` instead of searching `App.tsx`
for literal strings. Its other tests stay as they are.

### 6.4 The rule against drift (proposed for CLAUDE.md, your go)

> A new page, state or button names its place on the map and its next step: an entry in
> `webapp/web/src/shell/pages.json`, its states in `next/<page>.json`, and its buttons as verbs from
> `next/actions.json`. `tests/test_page_registry.py` and the browser test's "every page has a way
> forward" fail otherwise.

### 6.5 Where coming features go, so the map holds

| Coming | Its place |
|---|---|
| Reviewed status (#28) | the status slot on Questions rows and the question page; a Waiting line |
| An issue names its questions (#35) | the slot on the issue page and in New issue; Start working then preselects |
| Code steps as boxes, editable arrows (#27) | the Pipeline page |
| Checks, golden examples (#29, #12, #30) | new Pipeline tabs |
| The app guide (#34, #21) | **?** and Reference pages, one chapter per page id |
| Typed settings per layer (#11) | the Rules tab |
| A real Moodle sync (gitsync plugin, #25) | the Moodle page and `MoodleDownload`, as a new kind |
| PreTeXt books | the bank's destination slot reads "Book" (no new place), and the road's "In the book" end |

---

## 7. Issues it closes or advances

| Issue | What the restructure does | Verdict |
|---|---|---|
| **#23** back link | Fixed on 2026-10-22; the page list now also fixes the three wrong names (new quiz, batch, quizzes/pipeline) | **close now** (your go) |
| **#26** preview on a draft | Fixed on 2026-10-22 | **close now** (your go) |
| **#7** first-open overview | Rewritten as the map, from the page list; never over Setup; the same words on Setup's Ready step | **closes** with slice S0 |
| **#22** model back to Settings | One home: the Pipeline boxes; Instructions shows them read-only; Settings › Assistants goes | **closes as done differently** (§9 Q3) |
| **#5** issues in the app | Tabs kept under To do; actions in words; draft links open drafts | **closes** after S4 |
| **#6** chat drives the app | Dock and one conversation kept; the AI page follows its conversation; `show_page` tied to the page list | **closes** after S2 |
| **#27** everything editable | Pages, places, next steps, roads and verbs are data with a default, each field marked fixed or layerable, with an overlay that can touch only the layerable ones; the "yours against the default" mark | **advances** (the yardstick) |
| **#8** quizzes | Under Moodle; finishable in the app; made from ticked questions or a finished batch | **advances**; a real import test stays #25 |
| **#15** batches | One click from the Issues row; on the Waiting box, In progress and the run pill; a Next bar when done | **advances** |
| **#13** the onion | Instructions with the "your copy" mark and Back to default; Rules in the same area | **advances** (the diff view is later) |
| **#11** layered defaults | Rules beside the assistants, with room for typed settings | **advances** |
| **#21 / #34** the app guide | The page list is its table of contents and its drift check; write the chapters after the slices land | **unblocked** |
| **#28** reviewed status | a status slot on the bank row and the question page | **slot left** |
| **#35** an issue names its questions | a slot on the issue page and in New issue | **slot left** |
| **#19** layered folders | page modules sit in folders that match the places (`work/`, `moodle/`, `next/`) | **aligned** |

**GitHub writes need your go:** close #23 and #26 now; close #5, #6, #7 and #22 as their slices land.

**Leftovers, as proposed issues** (never TODO.md lines):
- `show_page` opening a question's draft (`?v=draft`), a #6 leftover;
- the Concierge's twin of Download for Moodle for several questions (every manual action gets its agent twin later);
- the editor's name, feedback and tags are read-only, with no other way to change them;
- the "Technical names" switch;
- whether "write me a question" in the chat should skip filing an issue, as + New question does (the Concierge's prompt: your words);
- splitting `webapp/web/e2e/browser_test.py` into one file per place;
- Forgejo, and gitsync drafts on a real bank (#5 leftovers).

---

## 8. Build slices (for the builders)

### 8.1 Order

1. **S0 (shell and page list)** and **S0s (server fixes, contracts, the assistants' words)** are built in parallel. They share no file. Both finish (S0s its first half) before any front-end slice starts.
2. **To Michele, together** (§9 Q1): S0's screenshots on the stand-in (top bar, home with the Waiting box, an empty bank, one Next bar) as the mockup, and the assistants' words for the new places, drafted by S0s. Names and order are one-line edits in `pages.json`.
3. **S1–S6** are built in parallel, front end only, each owning its files; alongside them, **S0s applies the approved words** (its second half). Each runs `python tools/affected_tests.py --run` and `npx tsc -b` before handing over. Nothing is billed: the stand-in is enough for every slice.
4. **S7 (integration)**, one agent that is also the batch's independent check: applies every slice's browser-check changes, runs the browser test **once** at 1440×900, runs the full suite, updates the docs.
5. Afterwards, a person who has never used the app tries two jobs while someone watches (a colleague, or a Trieste colleague).

### 8.2 Rules for every slice

- No two slices edit the same file. S0 creates the empty `styles/questions.css`, `road.css`, `todo.css` and `moodle.css` and imports them; `editor.css` and `settings.css` exist and go to S3 and S6. Each slice creates its own `next/<page>.json` files.
- S0 writes every new client call and type in `api.ts` from the server contracts in S0s, so no front-end slice edits `api.ts`.
- Only S0s and S2 touch server files (S2 only `conversations.py`, where `joining_conversation` and `add_sitting` keep their signatures, since S0s calls them).
- `webapp/web/e2e/browser_test.py`: S0 edits it for its own changes, before the other slices start; from then on only S7 does. Every other slice lists its check changes for S7. (It is one long `main()`, and CLAUDE.md runs browser tests once per batch.)
- A confirmed bug fixed here gets its regression test in the same change.
- Agent-facing text (the `show_page` descriptions, the "Sees:" words, any first message to an assistant) changes only with Michele's approval: S0s drafts it for step 2; S7 brings any later draft.

### 8.3 S0: shell, page list, shared parts (size L, goes first)

**Owns:** `webapp/web/src/App.tsx`; `shell/AppShell.tsx`, `shell/pages.json` (new), `shell/pages.ts` (new), `shell/AreaTabs.tsx` (new), `shell/backTrail.ts`, `shell/agentNavigation.ts`, `shell/Overview.tsx`; `chat/useChat.ts`; `components/ui.tsx`, `components/NextSteps.tsx` (new), `components/nextActions.ts` (new), `components/DefaultChip.tsx` (new); `next/actions.json` (new); `moodle/MoodleDownload.tsx` (new); `work/AddToBank.tsx` (new), `work/parts.tsx`, `work/waiting.ts` (new), `work/WorkCard.tsx` (new); `bankData.ts`, `api.ts`, `main.tsx`, `tsconfig.app.json` (`resolveJsonModule`); `styles/app.css`, `styles/components.css` and the new empty slice CSS files; `tests/test_page_registry.py` (new); until S0 is done, `tests/test_show_page_tool.py` and `webapp/web/e2e/browser_test.py`.

**Does:**
- `pages.ts`: `PAGES`, `AREAS`, `pageAt(path, search)` (most specific first, `query` honoured), `labelFor` (replaces the 14 regexes), `hrefFor(id, params)`, `navFor(place)`, `areaOf`, `lastBank()` / `rememberBank()`, and the overlay merge that touches only layerable fields (§6.1).
- `App.tsx`: a `VIEWS` map (id → element); one route per address, built from `PAGES`; in development, it stops at load when a page has no view. `/` → the last bank, `/settings/assistants` → `/pipeline` (both `replace`, so Back skips them).
- The top bar from the list: three places with the current one marked, the third named from the bank's destination (Moodle by default); the line before Pipeline; Agents gone; the last bank everywhere; the bank switcher keeps the place; "Finish later" asks once, worded by who you're talking to (§2.1); the To do count from `waiting.ts` (no reads of its own; this tab's conversation left out).
- `waiting.ts`: local lines at once, draft and issue lines when their read returns, through To do's 5-second store.
- `BankHead` loses its tabs and links and gains **Your materials**. The **?** map is built from the places' descriptions, opens once, is gated on Setup, and exports its map part for Setup's Ready step.
- `backTrail.ts`: `pageOf` counts an area's tabs (from the list) as one page, as it does Settings.
- `agentNavigation.ts`: keeps its `case` names, each body becomes `hrefFor(…)`; `settings` + `assistants` → `/pipeline`; the fallback bank is the address's, then the sitting's, then the last one used.
- `useScreen` adds the page's place and name from `pageAt`, and in development stops when the page's own `page` value disagrees with the list's `screen`. No page file changes.
- `Road` reads `roads` from the list. `NextSteps` draws a page's state from `next/<page>.json` in its two forms (head, Next bar) with the verbs, links and handlers rule (§4.1).
- `AddToBank` takes `{kind: "draft", bank, branch}`, `{kind: "edit", sitting, seq}`, `{kind: "review", sitting}` or `{kind: "batch", bank, n, position}`. It owns the words, the one confirm rule (asks again only to say it closes an issue, someone else is on it, or there is a warning), the busy and error states, and tells the page when it's done, so the page shows its Next bar.
- `MoodleDownload` takes `{kind: "questions", bank, paths | category, branch?}`, `{kind: "edit", sitting, seq}` or `{kind: "quiz", bank, quiz}`. After the download its dialog gives the import line and the import page from `GET /api/moodle`; "Set your import page" only where desktop settings exist; for a quiz, the two numbered steps of §4.2.
**Accepts when:**
1. Every current route except `/` and `/settings/assistants` opens the same view as before.
2. `labelFor` of `/banks/b/new-quiz` is "New quiz", of a batch "Batch for issue #n", of `/pipeline` "Pipeline", of quizzes "Moodle".
3. The bar shows Questions · To do · Moodle with the current one marked on every page; there is no Agents button; Pipeline opens `/pipeline`.
4. On `/settings/keys` the switcher shows the last bank used; `/` opens it.
5. `/setup/github` shows no overview.
6. `tsc -b`, `test_page_registry.py` (tests 4 and 7 still off) and `test_show_page_tool.py` pass, and the browser test, with S0's own changes to it, passes before any other slice starts.

**Browser checks (S0 applies these itself, plus any other check its changes break, such as one that went through the bank head):** update "first open: what this app does", "top bar: the bank switcher", "back link: to the page you came from" (the new names; `/settings/assistants` lands on Pipeline; Instructions reached through Pipeline), "In progress: one tab, not a second button" (no Agents link either), "AI road: the run pill opens…; Stop from the top bar" (Finish later asks), and the four that start at `/` (bank pinned, so they don't depend on which bank an earlier check left). New: "top bar: three places, the current one marked, on every page"; "home: `/` opens the last bank"; "back from a tab skips its sibling tabs".

### 8.4 S0s: server fixes, contracts and the assistants' words (size M, parallel with S0)

**Owns:** `webapp/server/app.py`, `agents/new_question.py`, `webapp/server/requests_routes.py`, `agents/bank_requests.py`, `webapp/server/moodle_routes.py` (new), `agents/moodle_export.py`, `webapp/server/standin.py`; tests `tests/test_webapp_editor.py`, `tests/test_new_question_pipeline.py`, `tests/test_bank_requests.py`, `tests/test_moodle_export.py`, `tests/test_moodle_routes.py` (new). In its second half, after Michele's go: `agents/show_page_tool.py`, `agents/app_service.py`, `tests/test_app_service.py`, `tests/test_show_page_tool.py`.

**Does, each with its regression test:**
- `POST /api/new-question` refuses without an AI key (422, in words: "Writing with the AI needs an AI key. Add one in Settings › AI keys, or write it yourself.").
- `POST /api/new-question` accepts `change_path`: a fresh draft on a question already in the bank, with no issue, as + New question does for a new one. First read how `agents/planned_authoring.py` and `run_new_question` make a draft in EDIT mode. **If it can't be done cleanly, say so before S1 starts; Change with the AI then stays out** (no button that does nothing).
- `edits/add` refuses a question with no question text ("A question needs its text before it goes in your bank. Nothing was changed."), as well as one that doesn't build.
- The blank template (`blank_question`) gives node 1 the teacher's answer `ta1`, so a blank form builds and doesn't open red.
- The drafts list gains `author` and `holds` (questions, plan only, quiz, rules).
- `POST /api/banks/{b}/drafts/merge` accepts a quiz draft after the quiz's own check (`agents/quiz.py`), and refuses a draft holding only a plan ("This draft has only a plan; nothing to add yet.").
- New `POST /api/banks/{b}/drafts/continue {branch, path, conversation_id}`: a Planner sitting on the draft (`resume_branch`). It and `POST requests/{n}/plan` share one helper pulled out of `plan_draft`, with an optional issue: the issue's text as first message when there is one, else a fixed line (agent text: Michele's words; proposed "Carry on with this draft: {name}."). One way to start a Planner on a draft, not two.
- New `POST /api/banks/{b}/moodle-export {paths? | category?, branch?}` in `moodle_routes.py`: one Moodle XML file with the categories kept, `make_import_safe` on every question, refusing a path the bank doesn't hold. Its test checks that no compact element survives. And `GET /api/moodle`: the import page from `moodle_import_url()`, and whether it can be set here (desktop only).
- `standin.py`: answers for the new routes, plus the fixtures every slice's new checks need: an issue assigned to you, a plan-only draft, a quiz draft, an issue with sub-issues, an empty bank, and the import page set and unset.
- **Drafts the assistants' words for step 2** (§8.1), and applies them in its second half once Michele approves:
  - `show_page` descriptions with the new place names: `drafts` "a bank's To do › In progress: drafts not in the bank yet", `requests` "a bank's To do › Issues", `quizzes` "a bank's Moodle page: download questions for Moodle, and its quizzes", `agents` "Pipeline › Instructions: what each assistant is told", `pipeline` "…the one place to change them", `batch` without "and costs" (stale since 2026-10-23); a test checks each description names its page's current place;
  - the "Sees:" line and the assistants' screen note, built from the place and name the screen now sends through two templates approved once (proposed: "Sees: {place} › {label}, {bank}"; the assistant hears "the {place} › {label} page of bank '{bank}'"). Pages that show one thing keep their own line (a question's name, "Issue #12"). A later rename then reaches the assistants with no new text;
  - Carry on with the AI's first line.

### 8.5 S1: Questions, home and materials (size M)

**Owns:** `pages/BankPage.tsx`, `pages/QuestionPage.tsx`, `pages/MaterialsPage.tsx`, `work/QuestionWork.tsx`, `work/bankDialogs.tsx`, `work/WaitingForYou.tsx` (new), `next/questions.json`, `next/question.json`, `next/waiting.json`, `next/materials.json`, `styles/questions.css`; `tests/test_webapp_materials.py`.

**Accepts when:** the Waiting box shows at most 3 lines, nothing when nothing waits, and never holds up the list; an issue's line opens the issue with its Start dialog; an empty bank shows the start card with both roads; categories stay closed, each row with its count and first two titles, and a one-category bank opens it without the preview preload; ticking shows Download for Moodle first, then Make a quiz from these (→ `/new-quiz?questions=…`), Move, Delete; the repeated column is gone and the #28 slot is there; "Draft open" links to the draft; the question page offers Edit, Change with the AI (only if S0s delivered change mode) and Download for Moodle, with Plan in "..."; a draft shows its road and `AddToBank`, not `MergeDraft`; a plan-only draft shows "Only the plan so far" with Carry on with the AI and makes no preview call (walk S1 #5); the materials page sits under Questions; find why a brand-new AI question opens as "Version 3 of 3".

**Browser checks (for S7):** update "list: grouped by category, idnumber and tags on every row", "list: search, category, folding", "bank: a ticked question moved to a new category, then deleted", "question: variants, an older version, back to current", "in progress: a draft's page shows the draft…" (Add to bank), "materials: add private and shared" (from the Questions head). New: "Waiting for you shows a review ready and an assigned issue"; "empty bank: the start card"; "a closed category shows its count and first titles"; "ticked category: Download for Moodle gives one file".

### 8.6 S2: the AI road and the chat (size L)

**Owns:** `pages/NewQuestionPage.tsx`, `pages/ConversationPage.tsx`, `pages/PlanPage.tsx`, `chat/ChatDock.tsx`, `chat/ChatPanel.tsx`, `chat/ChatProvider.tsx`, `chat/attachments.tsx`, `chat/transcript.ts`, `chat/conversation.tsx`, `webapp/server/conversations.py`, `tests/test_webapp_conversations.py`, `next/new_question.json`, `next/conversation.json`, `next/plan.json`, `next/chat.json`, `styles/road.css`.

**Accepts when:**
1. With the chat opened on Past conversations, Start planning (and an issue's Start working) shows the Planner's message and Build it on the page; the new conversation is in the Past list at once (walk S1 #1).
2. **The Planner's turn**: while it reads, the page says "The Planner is reading your description…"; when it asks, the page says "Answer in the chat beside this page", opens the chat if hidden and puts the cursor in its box, with no filled button on the page.
3. Plan ready → one filled button on screen, Build it, on the plan card; the chat foot's Build it is hidden while the page shows it; the plan in the chat is a short card, not raw capitals.
4. The review card has one filled button, `AddToBank`; the student's answer is shown as maths, and the question in plain words ("Should this answer get full marks?" Yes / No), with test and PRT names under Details (walk S1 #2). If the Planner's prompt writes that question, the new wording goes to Michele.
5. Added → Download for Moodle is filled; kept or stopped → Carry on with the AI (`drafts/continue`).
6. The title is the question's name; a fix reads "Changing: {name}" and shows the bank's version until the draft has one; the origin line is true.
7. New question preselects by key and `?way=`; without a key the AI card can't start and says why; `?change=` mode; a **Your materials** link; one line when the chat is mid-conversation ("Starting here ends your chat with the Concierge").
8. Chat: a handoff shows a link line "Writing “{name}” with the Planner · Open its page" (no screen move); a divider between conversations' sittings; one New chat; the agent's role line in the head; "Ended when you started a new question" instead of "Stopped by you"; materials always in the paperclip menu; the empty line as §9 Q4 decides.
9. Plan page: "none" → Plan it with the AI; saved on a draft → Build it with the AI; Done → the back link.

**Browser checks (for S7):** update "AI road: New question, plan, Build it, review with a mark to confirm, Add to bank", "photo road", "start working with the AI author: the Planner opens on the draft", "chat: open by default on the bank page" (the empty line), "chat: a reload comes back…; Past conversations lists it", "plan: a question's plan as sections", "plan: the Planner's draft opens". New: "fresh tab: the AI page's column follows its conversation"; "the Planner asks: the page says where to answer, and the cursor is in the chat".

### 8.7 S3: the hand editor (size M)

**Owns:** `pages/EditorPage.tsx`, `editor/*`, `next/editor.json`, `styles/editor.css`.

**Accepts when:** a blank form shows no red before the first edit or Check, with question text, model answer and node 1 open; errors name nodes as the form does ("Node 1", not "NODE 0"); Add to bank is `AddToBank`, off with the reason in words while there is no question text or it doesn't build (the server refuses too, S0s); the road ticks Check only when a check ran; after Add the page stays and shows the Next bar (no jump to the question page); "Done editing" and the leave dialog go back where you came from (the issue included); Download uses `MoodleDownload`; one filled button in the head; the Moodle-shaped sections are untouched.

**Browser checks (for S7):** update "hand road: a blank form with Moodle's first input and tree", "editor: Check with STACK, Save draft, Add to bank, Download for Moodle", "editor: Done editing with unsaved changes asks", "edit: opens on the preview's variant, and Back keeps it", "start working by hand… listed in Drafts" (In progress). New: "blank form opens calm; an empty question can't be added".

### 8.8 S4: To do (size M)

**Owns:** `pages/DraftsPage.tsx`, `pages/RequestsPage.tsx`, `pages/RequestPage.tsx`, `pages/BatchPage.tsx`, `work/dialogs.tsx`, `work/MergeDraft.tsx`, `work/workData.ts`, `next/drafts.json`, `next/requests.json`, `next/request.json`, `next/batch.json`, `styles/todo.css`.

**Accepts when:** To do shows In progress · Issues as `AreaTabs`; In progress puts "Waiting for you" first and uses `WorkCard`s with words (See it · Add to bank · Carry on with the AI; a quiz draft: Open the quiz · Add to bank) and a small On GitHub link; an issue with sub-issues offers Run as a batch on its row, and one click lands on "Start with N questions"; yours come first; an issue's draft links open the draft, with Add to bank; the Start dialog says "issue", its question picker is searchable and shows each question's category, and it preselects a question only when the issue is already tied to one; every Add to bank here (draft, quiz draft, batch row) is `AddToBank`, and `MergeDraft` becomes a thin wrapper over it (S7 removes it once nothing imports it); a done batch offers Download all for Moodle and Make a quiz from these; the stale "Settings › Assistants" line points to the Pipeline's orchestrator box; the #35 slot is on the issue page and in New issue.

**Browser checks (for S7):** update "requests: the bank's issues with who is on them, sub-requests nested", "a request: comment, assign someone, their soft flag", "a request closed as done shows under Closed", "In progress and Issues read GitHub again when shown; a batch still going leads back to its page". New: "Run as a batch from the row"; "a quiz draft added to the bank from In progress".

### 8.9 S5: Moodle (size M)

**Owns:** `pages/QuizzesPage.tsx` (the Moodle page and the quiz page), `pages/QuizEditor.tsx`, `next/moodle.json`, `next/quiz.json`, `next/quiz_editor.json`, `styles/moodle.css`.

**Accepts when:** the Moodle page opens with Download for Moodle (a category menu, "All questions" first, and a "Tick questions on Questions" link, no second list) and the plain line "This app doesn't connect to Moodle: you download a file and import it on your Moodle's import page", then the import link or "Set your import page" (desktop only), then the quizzes and New quiz; a gitsync bank's page says it is linked to Moodle and that questions reach it when the bank is synced with gitsync's own tool; 3 ticked questions give one file that imports as 3 (checked through S0s's test); a quiz made from ticked questions can be added to the bank (`AddToBank`) and downloaded without leaving the app, and its download dialog gives the two steps; the quiz page has one filled button per state; the quiz editor starts from `?questions=`, its picker ticks several, Cancel goes back, the review-options table isn't clipped.

**Browser checks (for S7):** update "quizzes: the editor makes a quiz, changes it on its draft, shows a problem, asks before leaving" (Moodle place; Add to bank), "chat: an agent opens a quiz and its editor, by the quiz's name" (back name "New quiz"). New: "Moodle page: a category downloads in one file, and the import link shows"; "a quiz's download gives the two steps".

### 8.10 S6: the Pipeline area, Settings and Setup (size M)

**Owns:** `pages/PipelinePage.tsx`, `pages/AgentsPage.tsx`, `pages/DocumentationPanel.tsx`, `pages/RulesPage.tsx`, `pages/SettingsPage.tsx`, `pages/SetupPage.tsx`, `settings/assistants.tsx`, `settings/parts.tsx`, `next/setup.json`, `styles/settings.css`; tests `tests/test_webapp_settings.py`, `tests/test_webapp_agents_page.py`, `tests/test_webapp_rules.py`.

**Accepts when:** the four tabs reach Pipeline, Instructions, Reference pages and Rules, and Rules uses the last bank from any page; a model or effort is changed only on a Pipeline box, and shown read-only elsewhere; `DefaultChip` marks a box off its recommended settings and a changed instruction part; "For all assistants" (prompt caching, Back to recommended, batch limits) is folded on Pipeline; the Pipeline page says the arrows can't be changed yet; Instructions shows each assistant's role and links to Rules; Rules has no "This issue" tab and says "Accept the change"; Settings shows Basics, Yours, For experts, with `SECTIONS` kept as one array in today's order and each entry gaining its group as a third element (`["keys", "AI keys", "basics"]`), so `test_show_page_tool.py` still matches it; `assistants` stays in it, hidden from the list (S0 redirects its address); Settings › Moodle says where its link is used; the dev server's "Settings live in the desktop app" gets a way out; Setup's Ready shows the map and "Write my first question" follows the AI choice; outside the desktop app Setup says it needs the desktop app; ALPHA doesn't stretch; no stale "Settings → Assistants" line.

**Browser checks (for S7):** update "pipeline: from the top bar, a box per assistant with its arrows", "agents: parts per assistant, your copy saved and kept, back to default" (the Instructions tab), "documentation: a page found, switched off and on" (Reference pages), "rules: My rules for every bank and one bank, the order, the bank's as a pull request merged" (Accept the change), "rules: the page follows the chat's saves", "chat: an assistant changes your copy of a part, the page follows, Undo".

### 8.11 S7: integration and the independent check (one agent)

- Applies every slice's browser-check list to `webapp/web/e2e/browser_test.py` and adds **"every page has a way forward"**: it visits each page of the list the stand-in can reach and, inside `main#main` (the top bar and the chat dock don't count), expects a filled button or a Next bar, or, on an expert page marked "no ending", a back link; and at most one filled button in `main` per state ("one obvious primary"). Runs it once at 1440×900; fixes or sends back.
- Switches on `test_page_registry.py`'s tests 4 and 7; removes `MergeDraft` once nothing imports it.
- Runs `FULL_SUITE=1 python -m pytest -n auto -q` (shared files changed).
- Updates `docs/pipeline/system_map.md` ("Web app: pages", "Shared parts", the stale Settings › Assistants line), `reference/app/0_overview.md` (still a DRAFT, for Michele), and writes the `PROJECT_LOG.md` entry with the why and the options not taken (the appendix below).
- Brings Michele any agent-facing draft found after step 2 (the review card's question, if the Planner's prompt writes it); applies nothing he hasn't approved.
- Proposes the CLAUDE.md rule (§6.4) and the leftover issues (§7).
- Reports wall-clock time and tokens for the whole run.

---

## 9. Open questions for Michele

**Answered 2026-10-30: yes to all five recommendations below**, with two changes to the order in §8.1:
- **No stop after S0.** Everything is built in one run; Michele judges the finished app (screenshots), and names or order stay one-line edits.
- **The assistants' words** (`show_page` descriptions, the "Sees:" templates) are drafted by S0s and used at once, marked **DRAFT** in the log for Michele to review afterwards (a one-time exception to co-authoring agent text).
- Added after S7: **a walk round on the finished app**: three walkers (newcomer teacher on the same jobs as the first walk, experienced STACK user, consistency + accessibility), one verifier, one fixer.
- GitHub: #23 and #26 closed now; #5, #6, #7 and #22 close as their slices land; commits pushed at the end once the full suite and the browser test pass. The drift rule (§6.4) goes into CLAUDE.md.

1. **The map, and how you approve it.** Three places at the top (**Questions · To do · Moodle**), with **Pipeline** kept at the right after a thin line. *Recommendation:* yes, and let S0's real screenshots on the stand-in be the mockup, so the rest is built straight after; any name or order you change is one line. With the screenshots come the assistants' words for the new places (`show_page`'s descriptions and the "Sees:" templates, §8.4), so the chat and the screen agree from the first build. Keep "Pipeline" (your word on 2026-10-23). "Moodle" is the bank's destination slot ("Book" later for a PreTeXt bank); if it reads like a promise of a connection, "For Moodle" is the fallback.
2. **One verb into the bank: "Add to bank"**, replacing "Merge into the bank" (your wording, 2026-10-23); the bank's rules get "Accept the change". *Recommendation:* yes. "Merge" is a git word, and the walk met both on the same job.
3. **One home for an assistant's on/off, model and effort: its box on the Pipeline page.** Instructions (today's Agents) shows them read-only, Settings › Assistants goes, and #22 closes as done differently (its literal ask was Settings). *Recommendation:* yes. It is where you asked for them on 2026-10-23, and one editor per setting is the #27 rule.
4. **The empty chat's one line.** From "Ask about your bank or the question you're on." to "Ask me to write a question, change one, make a quiz, or find something in your bank." It stays one line, with no greeting and no suggestion buttons (your "blank chat", 2026-10-05). *Recommendation:* yes. The walk showed the current line hides that the chat can write questions at all.
5. **The hand editor with the chat open.** The plan had the chat inside the editor; as built, the chat dock opens beside the editor's form and its own preview, three columns in 1440 pixels. *Recommendation:* keep the layout as built for this restructure (the dock can be hidden), and look at it after the fresh user's session.

---

## Appendix: where the two drafts disagreed, and why this way

| Topic | Newcomer draft | Modular draft | Chosen, and why |
|---|---|---|---|
| Base | — | — | **Newcomer's map, with the modular draft's piece shapes**: it starts from the jobs and their states, and the other draft had the better build. |
| Where the places sit | in the top bar | as tabs in the bank's head | **Top bar**: visible on every page, it answers "where am I"; the bank head gets lighter. |
| How many work places | 3 (Questions, To do, Moodle) | 4 tabs (Questions, Quizzes, Issues, In progress) | **3**: In progress and Issues are both "not finished", and quizzes belong with the hand-over to Moodle. |
| A line in the bar | — | between work and how it works | **Taken**: it shows the two layers with no mode switch. |
| The expert button's name | Pipeline | Assistants | **Pipeline**: your word for that button (2026-10-23); renaming is one line (Q1). |
| The expert area's navigation | tabs | a left rail | **Tabs**: one `AreaTabs` piece shared with To do; a rail would take width beside the chat dock. |
| Materials | expert | basic, in the expert area | **Basic, under Questions**: they are the teacher's own notes and files, met from the Questions head, New question and the paperclip; in the Pipeline area, opening them would show the expert tabs mid-job. Moving them is one `place`. |
| The Agents table | removed | read-only | **Read-only**: it met #22's real need, seeing all models side by side, without a second editor. |
| Where next steps live | inside the one page list | one file per page, plus a verb list | **One file per page plus the verb list**, and a page's states live only there: parallel slices share no file, and one verb list keeps one word per act. |
| The page list's reader | `pages.tsx` with the components | `pages.ts`, components in `App.tsx` | **`pages.ts`**: back links and agent navigation read it without loading every page. |
| Change with the AI | New question in a change mode | puts the cursor in the chat | **Change mode**: the same direct road as + New question, no Concierge turn billed, no issue filed; hidden if the server can't do it. |
| Hand editor's Add to bank | Add runs the check and refuses | off until a separate Check passed | **Add runs the check** (as today) and refuses an empty or broken question, on the server too: one click fewer, and a server guard can't be skipped. |
| A blank form | calm until the first edit | fix the template (node 1 = `ta1`) | **Both**: the template removes the cause; the calm state covers the rest. |
| The Start dialog's preselect | guess the question from the issue's title | only when known | **Only when known**: the walk's worst default was a wrong guess; a searchable picker costs one click. |
| The run pill while it waits | "Finish later", with a confirm | a quiet "End", with a confirm | **"Finish later", quiet, one confirm**: it says what happens (the draft stays). |
| Add to bank's second confirm | kept | only when it says something | **Only when it says something** (closes an issue, someone else on it, a warning): the review card is already the decision. |
| The bank rules' verb | "Add to the bank's rules" | "Accept the change" | **Accept the change**: a rules change can edit or remove a rule. |
| Settings › Assistants | id kept, address redirected | id removed from Settings and from `show_page` | **Id kept, redirected**: no agent-facing text changes, for no gain on screen. |
| Import page not set | an inline field on the Moodle page | a link to Settings › Moodle | **The link**: one home per setting (#27). |
| The bulk download route | new `moodle_routes.py` | in `bank_admin_routes.py` | **New module**: one slice owns it, and a real Moodle sync (#25) lands in the same piece later. |
| Server work | spread across slices | spread across slices | **One server slice (S0s), parallel with the shell**: the front-end slices then never share a server file. |
| The browser test | split per slice in S0 | no slice edits it; integration applies all | **S0 updates the checks its own changes break (it runs first, alone); integration applies the rest**: the file is one long `main()`, and CLAUDE.md runs browser tests once per batch; the split becomes a proposed issue. |
| Mockup first (2026-10-04) | a mockup before building | S0's screenshots are the mockup | **S0's screenshots, your call (Q1)**: the nav is data, so your changes are one-line edits, and a session is saved. |
| "Pull request #N" | "On GitHub ↗" | "Draft #N ↗" | **"On GitHub ↗"**, the number in its tooltip: the number means nothing inside the app. |
| The first-open map | on Setup's Ready step | on the first bank page | **Both**: Ready on the desktop (marks it seen); the first bank page on the web. |
| Categories on a small bank | folded, as today | open up to 30 questions | **Closed, as you asked (2026-10-08)**, each row showing its count and first two titles, so the first view isn't three grey rows; a one-category bank opens it without rendering previews ahead. Opening them all would also have rendered up to 30 questions on IDEMS's STACK server at every open, the option you turned down that day. |

## Turned down from the critic's review

- Rejected: building `show_page`'s descriptions from `pages.json` while the app runs, because the packaged
  server ships `definitions/` and the built pages, not the web sources it would read. The descriptions stay
  approved text, and a test checks each one names its page's current place; the "Sees:" line and the
  assistants' screen note do come from the bar's words, sent with the screen (§8.4).
