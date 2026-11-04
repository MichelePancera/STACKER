# Concept: Teacher-first ("Describe it, try it, take it to Moodle")

One UI concept for the STACK web app, pushed as far as it goes in one direction: **a maths teacher who has
used Moodle quizzes, never git, never STACK's internals, and has 20 minutes.** It does not try to be balanced.

Written 2026-10-03, read-only. Grounded in `scratchpad/webapp/ground_parity.md` (what the dev UI does),
`ground_content.md` (real sample questions, STACK-API surface), `ground_single_user.md`, `ui/prt_editor.py`,
`ui/run_status.py`, `agents/planner.py`, `agents/planned_authoring.py` and
`reference/examples/on-demand/quadratic_factoring.xml`. Repo paths are relative to
`C:/Users/ACER/stack-agents-michele`. **UNVERIFIED** marks anything not checked. **ESTIMATE** marks a
reasoned guess. **ILLUSTRATIVE** marks example values that show a screen's shape, not data from a real run.

---

## 0. Key points first

1. **One question, one road.** Every question moves along one visible road: *Plan → Build → Review → In
   your bank → In Moodle*. Every screen's single primary button is "the next step on the road" for the
   question you are looking at. That one rule is the whole navigation model.
2. **Only two places, plus one helper.** *Questions* (your bank) and *Materials* (your uploads). The
   *Assistant* is not a place. It is a panel that sits beside whatever question you are looking at.
   Settings and Usage live under your avatar.
3. **Git is never shown, only named once.** A question is either **In your bank** (the bank's current
   version) or has a **Draft** (changes not in the bank yet). "Save" keeps a version of the draft.
   "Add to bank" makes the draft the current version. Under the hood: draft = the question's session
   branch + PR, add to bank = merge. A "Show on GitHub" link exists for anyone who wants it.
4. **The review is a checklist, not a chat.** At the end of a build the teacher sees the draft (live, try
   it), the Planner's short review, and "Check these answers" cards, one per qtest observation, each
   asking in plain words "a student who types this gets this mark: is that what you want?". "Add to
   bank" stays disabled until every card is answered. This maps one-to-one onto the Planner's
   `qtest_verdicts`, which APPROVE requires in full (`agents/planner.py:862-881`).
5. **Stop is in the top bar, on every screen, whenever anything is running.** That fixes parity
   finding 2 (today Stop is only inside the chat panel, `ui/chat_panel.py:457-468`).
6. **The hand editor is the Moodle form, explained.** Same sections, same labels, same PRT node table and
   tree, as the standing rule says. Teacher-first adds only a one-line plain explanation under each
   Moodle label and a "summary line" on every collapsed section. It does not invent a simplified editor.
7. **Six things this concept needs that the code does not do today** (detail in section 9): a "start
   the Planner on a new question with this brief" entry point; structured review buttons (today the
   decision is the Planner's reading of chat text); a human "Add to bank" (merge) action; a pause
   between build rounds that is not only a settings-change pause; per-provider BYOK; and a hosted run
   registry so a run survives a refresh.

---

## 1. The concept in one paragraph

You describe the question you want in your own words, the way you would to a colleague ("factorise a
quadratic with random whole-number roots, one answer box"). The assistant asks you a few questions,
shows you a plan written as *what students will see, what changes between students, how answers are
marked, what students are told*, and builds it when you say so. You watch it work in plain sentences
("Checking the draft with STACK…"), with its thinking visible underneath and a Stop button that is
always there. When it is done you **try the question as a student** right on the page, answer a short
checklist of "is this the mark you want?" cards, and press **Add to bank**. Then **Download for Moodle**
and a button that opens your own Moodle import page. Everything else (models, effort, question tests,
the PRT tree, versions, GitHub) is one click away and never in the way.

### Core metaphor: a question's road

```
  Plan  ──►  Build  ──►  Review  ──►  In your bank  ──►  In Moodle
 (talk)    (watch)    (try + check)   (a version)     (download + import)
```

Every question sits somewhere on this road. The road appears as a thin step bar at the top of the
question page (section 3, S6-S10). It is not a wizard you cannot leave. It is a "you are here" sign.
You can jump back (ask for changes) or skip ahead (edit by hand, then Add to bank) at any time.

### What is always on screen

```
+--------------------------------------------------------------------------------------------------+
| [◇ App]  Bank: Linear algebra ▾    Questions   Materials        [ + New question ]   ●Run pill  ?  (M)|
+--------------------------------------------------------------------------------------------------+
```

- **Bank switcher** (left): which question bank you are in. One bank for most teachers; the switcher
  only becomes a menu when there is a second.
- **Questions / Materials**: the only two places.
- **+ New question**: always the same place, always the same words.
- **Run pill**: appears only while the assistant is doing something, on every screen:
  `● Writing the draft · attempt 2 of 3   [■ Stop]`. Click the text to jump to the question it is
  working on. While the assistant is waiting for you it reads `● Waiting for your answer` (no Stop,
  because nothing is running and nothing is billed; an "End this conversation" item sits in its menu).
- **?**: help drawer with the "Words used here" glossary (parity A2) and "Show me around again".
- **(M)** avatar menu: Settings, Usage, Banks, Sign out.

### How you move

- From **Questions**, click a question: it **opens and previews**, nothing else (standing rule; parity
  B2). No agent starts, nothing is billed, no draft, branch or PR is created.
- On a question, the right-hand **Assistant panel** is where you ask for changes. Typing and sending is
  what starts work (the moment billing can begin is the moment you press Send; the panel says so).
- **Edit it myself** swaps the student preview for the Moodle-like form, with the preview moving to the
  right. **Done editing** swaps back.
- **Back** (`← All questions`) always returns to the list with your filters kept.
- Deep links: every question, version and run has a URL. A refresh lands you on the same view.

---

## 2. Words we use (and the words we do not)

The interface uses the left column. The right column is what the code calls it. The "?" drawer shows
this table, so the mapping is never hidden.

| On screen | What it is underneath | Note |
|---|---|---|
| **question bank** ("your bank") | a git repository (GitHub today; Forgejo later) | Moodle also has a "question bank". First-visit copy says: "Your bank is your own copy of your questions, with every version kept. It is separate from Moodle's question bank: you move questions into Moodle by downloading them." See flag F14. |
| **In your bank** | the question on the bank's main branch | |
| **Draft** | an open editing session: branch + PR | "Draft" badge is amber. One draft per question (flag F5). |
| **Save** | a commit on the draft's branch (and, the first time, the branch and PR) | Pressing Save *is* asking for the commit (`agents/human_edit.py:389`). |
| **Add to bank** | merge the draft into main | New human action (flag F3). The Planner's APPROVE does the same. |
| **Keep as draft for later** | Planner decision PAUSE | |
| **Discard this draft** | Planner decision ABANDON (or closing the PR) | |
| **Ask for changes** | Planner decision REJECT with feedback to the Author | |
| **version** | a commit of that question | "Version 3 of 3 (current)". v1 = oldest (parity B4). |
| **example** (of a random question) | a seed / deployed variant | "Example 2 of 5". Moodle calls it "Question variant". |
| **answer box** | input | The editor keeps Moodle's word "Input" with "answer box" as its explanation. |
| **marking** / **how answers are marked** | PRT | Editor section title: "Potential response trees (how answers are marked)". |
| **test answers** | question tests (qtests) | Collapsed by default everywhere (standing rule). |
| **worked solution** | general feedback | Editor keeps "General feedback", explained as "the worked solution students see after answering". |
| **the assistant** | Concierge + Planner (+ Retriever, Author) | Names still appear as small labels on messages and thinking (section 5). |
| **STACK check** | a STACK-API `/test` + validation run | "STACK" is named: teachers who chose STACK know the word. |
| **AI access** / **AI key** | provider API key | |
| **materials** | uploaded files (D9) | |

Words that never appear on a normal screen: branch, commit, PR, merge, push, repo, seed, qtest, PRT
(outside the editor), CAS, Maxima, worktree, token, effort. "Advanced" areas (Settings → Assistant →
Advanced, the editor, Teacher's view) may use them, each with a hover explanation.

---

## 3. The screens

Desktop wireframes are drawn at ~1440 px (one character ≈ 14 px). Each screen says its **primary
action** (exactly one filled button), its **tablet (~800 px)** layout, and its real copy. Phones are out of
scope (section 8).

Sample content comes from `ground_content.md` §1.5 (P1 quadratic, P2 U07.02, P3 U09.08). House rules are
applied on screen even where the reference copies differ: **penalty 0**, follow-through scores **1**.
The reference files still say penalty 0.1 and follow-through 0.5 (`ground_content.md` §1.4).

### S1. Welcome and sign in

```
+--------------------------------------------------------------------------------------------------+
|  [◇ App]                                                                    Help    English ▾    |
+--------------------------------------------------------------------------------------------------+
|                                                                                                  |
|        Write STACK questions with an AI assistant.                                               |
|                                                                                                  |
|        Describe the question you want. The assistant plans it with you, writes it,               |
|        and checks it with STACK. You try it as a student, then download it for Moodle.           |
|                                                                                                  |
|        [  Continue with GitHub  ]                                                                |
|         Codeberg and other Forgejo sites: coming later                                           |
|                                                                                                  |
|        Why GitHub? Your questions are kept in your own GitHub space, with every version.         |
|        We never hold the only copy.   No GitHub account yet? Create one, free (about 3 min) ↗    |
|                                                                                                  |
|        ●───────○───────○───────○                                                                 |
|        Sign in  Your bank  AI access  Ready          Setup takes about 3 minutes.                |
+--------------------------------------------------------------------------------------------------+
```

- **Primary:** Continue with GitHub.
- **Loading:** button becomes `Signing in…` with a spinner. The GitHub page opens in the same tab.
- **Error, cancelled on GitHub:** "You didn't finish signing in on GitHub. Nothing was changed.
  [Try again]"
- **Error, GitHub unreachable:** "We can't reach GitHub right now. Try again in a minute; if it keeps
  happening, GitHub's status page says whether they have a problem ↗."
- **Returning user:** skips straight to Questions (or to the run they left, section 4 flow 9).
- **Tablet:** same, single column, step dots wrap under the button.

### S2. Setup: your question bank

```
+--------------------------------------------------------------------------------------------------+
|  [◇ App]                                                                Signed in as @mpancera   |
+--------------------------------------------------------------------------------------------------+
|   ●───────●───────○───────○                                                                       |
|                                                                                                  |
|   Where should your questions live?                                                              |
|   A question bank keeps all your STACK questions and every version of each one, in your own      |
|   GitHub space. It is separate from Moodle's question bank: you move a question into Moodle      |
|   by downloading it. You can add more banks later.                                               |
|                                                                                                  |
|   ┌──────────────────────────────┐ ┌──────────────────────────────┐ ┌──────────────────────────┐ |
|   │ ◉ Start a new, empty bank    │ │ ○ Use a bank I already have  │ │ ○ Look at a sample bank  │ |
|   │   Recommended if this is     │ │   For colleagues who already │ │   first                  │ |
|   │   your first time.           │ │   share a bank with you.     │ │   Read-only. Try the app │ |
|   │   Name: [ stack-questions  ] │ │   [Choose a repository ▾]    │ │   before setting up.     │ |
|   │   Private (only you and      │ │   Don't see it? Give the app │ │                          │ |
|   │   people you invite)         │ │   access to it on GitHub ↗   │ │                          │ |
|   └──────────────────────────────┘ └──────────────────────────────┘ └──────────────────────────┘ |
|                                                                                                  |
|                                                               [ Back ]   [ Create my bank ]      |
+--------------------------------------------------------------------------------------------------+
```

- **Primary:** changes with the chosen card: `Create my bank` / `Use this bank` / `Open the sample`.
- **Existing bank, checking:** "Checking *algebra-questions*… found 21 questions." If the repository has a
  `top/` folder of flat `.xml` files: "This bank is kept in step with Moodle by the gitsync plugin.
  Renaming and deleting questions is turned off for it, as gitsync needs." (layout detection: flag F13).
- **Existing bank, compact XML found:** "3 questions in this bank are in a short form that Moodle may
  import wrongly. They will be saved in the full form the next time you save them. [Which ones?]"
  (the import-safe rule; `bank_tools/stackcheck.py` already detects this, per CLAUDE.md).
- **Empty repository chosen:** "This repository is empty. That's fine: it becomes a new bank."
- **Error, no write access:** "You can read *algebra-questions* but not save to it. You can still
  look at and try its questions. To save, ask its owner (@owner) to give you write access, or start your
  own bank. [Use it read-only] [Start my own instead]"
- **Error, creating failed:** "GitHub didn't let us create *stack-questions*: a repository with that name
  already exists in your account. [Use that one] [Choose another name]"
- **Sample bank:** opens Questions with a ribbon "You're looking at a sample bank. Nothing here is yours.
  [Set up my own bank]". Its questions must be import-safe and follow the house rules, so the
  reference copies cannot be used as they are (flag F12).
- **Tablet:** the three cards stack vertically; the selected one expands.

### S3. Setup: AI access

The step looks different for the two pricing models. Both are designed; the product shows whichever
applies (or both cards if both are offered).

**Variant M (we provide the model, metered):**

```
|   ●───────●───────●───────○                                                                       |
|   The assistant is ready to use.                                                                 |
|   Your plan includes AI use up to [monthly allowance]. You can see what you've used at any time  |
|   under your avatar → Usage. You'll be asked before going over.                                  |
|   ▸ I'd rather use my own AI key                                                                 |
|                                                                               [ Continue ]       |
```

**Variant B (bring your own key):**

```
|   ●───────●───────●───────○                                                                       |
|   Connect an AI service                                                                          |
|   The assistant runs on an AI model from a provider you choose, billed to your account with      |
|   them. A typical question costs a few cents to a few dollars (ESTIMATE, see Usage).             |
|                                                                                                  |
|   Provider  [ xAI (Grok) ▾ ]       Anthropic (Claude) · xAI (Grok) · DeepSeek ·                   |
|                                    OpenRouter · Other (OpenAI-compatible address)                |
|   Key       [ •••••••••••••••••••••••••• ]  [ Test it ]                                          |
|             Where do I find this? (opens the provider's key page ↗)                              |
|   ✓ Key works. We store it encrypted and will never show it again, not even to you.              |
|                                                                                                  |
|   ▸ Skip for now: you can browse and edit questions, but not ask the assistant                   |
|                                                                [ Back ]   [ Save key and continue ] |
```

- **Primary:** `Save key and continue` (enabled after a passing test) / `Continue` (variant M).
- **Testing:** `Testing…` (one tiny call; ESTIMATE under a cent; the copy does not say "free").
- **Error, refused:** "That key was refused by xAI. It may be mistyped, expired or revoked. Copy it again
  from your xAI account and paste it here." (adapted from `ui/run_status.py:144-150`, with ".env and
  restart" removed, parity C12).
- **Error, no credit:** "The key works, but the xAI account behind it has no credit. Add credit on xAI's
  website, then test again."
- **Error, model not allowed:** "The key works, but it can't use Grok 4.6. Choose another model later in
  Settings → Assistant, or check the account."
- **Done:** the assistant's model choice is set automatically to a preset that uses **only the providers
  you have keys for** (flag F8: today's recommended set mixes Grok and Claude Haiku,
  `agents/agent_settings.py:225-235`).
- **Tablet:** same, single column.

### S4. Setup: ready

```
|   ●───────●───────●───────●                                                                       |
|   You're set up.                                                                                 |
|   Bank: stack-questions (new, empty) · AI: xAI key · Questions will be written in: English ▾     |
|                                                                                                  |
|   What would you like to do first?                                                               |
|   [ Make my first question ]        Look around first →                                         |
|                                                                                                  |
|   Optional, any time: the address of your Moodle's import page, so "Download for Moodle" can     |
|   open it for you.  [ https://moodle.your-school.example/question/bank/importquestions/... ]       |
```

- **Primary:** Make my first question (goes to S7).
- The Moodle import address is optional here and asked again, in context, at the first download (S13).

### S5. Questions (the bank)

```
+--------------------------------------------------------------------------------------------------+
| [◇ App]  Bank: Linear algebra ▾   Questions   Materials           [ + New question ]   ?   (M)   |
+--------------------------------------------------------------------------------------------------+
| Search questions…              Topic: All ▾   Status: All ▾   Language: All ▾      Updated 2 min ago ↻ |
|--------------------------------------------------------------------------------------------------|
| ▾ linear-algebra · 15 questions                                                                  |
|   Determine a cartesian equation of the plane          U07.02   it·en   In bank · v2              |
|   Bilinearity Orthonormal basis                        U09.08   it·en   ● Draft · saved 30 Sep    |
|   Determine parameter for invertible matrix            U06.13   it·en   In bank · v3              |
|   Ax=0 admits non trivial solutions                    U3.08    it·en   In bank · v1              |
|   …                                                                                              |
| ▾ on-demand · 6 questions                                                                        |
|   Factorise a monic quadratic (randomised)             —        en      In bank · v2              |
|   Venn diagram (randomised counts + shaded region)     —        en      In bank · v1              |
|   …                                                                                              |
+--------------------------------------------------------------------------------------------------+
```

Titles and folders are the real file names under `reference/examples/` (ILLUSTRATIVE as a bank: those
files are reference material, not a bank). Version numbers and dates are ILLUSTRATIVE.

- **Primary:** `+ New question` (in the top bar). Clicking a row opens S6 (preview only).
- **Row:** title · idnumber or "—" · languages · status. Tags show on hover and in the filter (parity
  B2). A question that exists only as a new draft (never added to the bank) **is listed**, with the
  badge `● New · draft` (fixes the dev UI quirk where it is invisible, `ui/navigation_row.py:433-436`).
- **Empty (new bank):** "Your bank is empty. Make your first question: describe it in your own words and
  the assistant does the rest. [+ New question]  Or bring in questions you already have:
  [Upload Moodle XML files]" (importing an existing Moodle export into the bank: flag F15).
- **Loading:** skeleton rows; "Opening your bank…" (first load downloads the bank, ~1-2 s measured in
  the dev UI, `agents/app_service.py:372-377`).
- **Error:** "We couldn't open *Linear algebra* on GitHub. [Try again] · If this keeps happening, check
  that the app still has access to it on GitHub ↗."
- **No results:** "No question matches 'eigen'. [Clear search]"
- **Tablet:** idnumber and language columns fold into a second line under the title.

### S6. A question (preview + assistant)

```
+--------------------------------------------------------------------------------------------------+
| top bar                                                                                          |
+--------------------------------------------------------------------------------------------------+
| ← All questions    Factorise a monic quadratic (randomised)                                      |
| Plan ─ Build ─ Review ─ ◉ In your bank ─ In Moodle             Version 2 of 2 (current) ▾        |
|--------------------------------------------------------------------------------------------------|
|  TRY IT AS A STUDENT                                      |  CHANGE IT                           |
|  Example 1  [↻ Show another example]                      |  Ask the assistant                   |
|  ┌──────────────────────────────────────────────────────┐ |  ┌────────────────────────────────┐  |
|  │ Factorise the following expression completely:        │ |  │ Tell it what to change, e.g.   │  |
|  │                    x² − x − 6                           │ |  │ "make the roots go up to ±9"  │  |
|  │ [ (x-3)*(x+2)                 ]                         │ |  └────────────────────────────────┘  |
|  │ Your last answer was interpreted as: (x−3)·(x+2)        │ |  📎 Use a file from Materials       |
|  │                                                        │ |  [ Ask the assistant ]  (secondary) |
|  │ [ Check answer ]                                       │ |  Nothing is charged until you send. |
|  │ ✓ Correct   Mark 1.00 out of 1.00                      │ |                                      |
|  └──────────────────────────────────────────────────────┘ |  ─────────── or ───────────          |
|  [Fill in correct answers]  [Start again]                 |  [ Edit it myself ]                  |
|  ▸ Worked solution                                        |                                      |
|  ▸ Teacher's view: example number, note, teacher's        |  GET IT INTO MOODLE                  |
|    answers and their marks                                |  [ ⬇ Download for Moodle ] (PRIMARY) |
+--------------------------------------------------------------------------------------------------+
```

The polynomial is P1's real question text with α = 3, β = −2 put into its question variables by hand
(`b = −(α+β) = −1`, `c = αβ = −6`, `ta = (x−3)(x+2)`). Which seed gives these values is UNVERIFIED.

- **Primary (contextual, the next step on the road):**
  - question in the bank, no draft: **Download for Moodle**;
  - question with a draft: **Add to bank** (with "Download the draft for Moodle" as a secondary);
  - draft that is still being built: none (the run card is there instead, S9).
- **Try it:** real inputs, live validation ("Your last answer was interpreted as…" is STACK's own
  validation text), Check answer, verdict **Correct / Partially correct / Incorrect** and the mark
  (parity E2). `Fill in correct answers`, `Start again`, `Show another example` (parity E2/E4). A random
  question with deployed variants shows `Example 2 of 5 ▾` like Moodle's "Question variant" (parity
  E4). A bilingual question shows `Language: English ▾` next to it (parity E5).
- **Version menu:** `Version 2 of 2 (current) · 1 Oct` / `Version 1 · 28 Sep`; a draft shows on top as
  `Draft · saved 30 Sep (not in your bank yet)`. Picking an older version shows an orange bar:
  "You're looking at version 1, not the current one. [Go to current] [Make this the current version
  again]" (the second action is a revert: flag F3).
- **Teacher's view (collapsed):** example number (seed), question note, each answer box's teacher answer,
  the mark the teacher's answers get per marking tree, with a red line if any is below full marks:
  "⚠ The teacher's own answer gets 0.5 in prt_ans1. Students giving the right answer would lose marks."
  (parity E7).
- **Loading preview:** the old render stays and fades into the new one (parity E3); first load shows
  "Preparing the question…" (a heavy Parsons question takes ~1.3 s to render, measured,
  `ground_content.md` §2.4).
- **Error, the question doesn't build:** "This version can't be shown: STACK reports *Error(s) in
  question-variables: …*. [Ask the assistant to fix it] [Edit it myself]" (the real message comes
  through our proxy, which fixes today's CORS blind spot, `ground_content.md` §2.3).
- **Error, STACK checker down:** "The question checker isn't answering right now, so we can't show the
  question. Your questions are safe. We'll try again by ourselves. [Try now]"
- **Tablet:** the assistant panel becomes a bottom sheet with one line ("Ask the assistant to change
  this…") that expands upward. Download stays in the header as the primary.

### S7. New question: describe it

```
+--------------------------------------------------------------------------------------------------+
| top bar                                                                                          |
+--------------------------------------------------------------------------------------------------+
| ← Cancel     New question                                                                        |
| ◉ Plan ─ Build ─ Review ─ In your bank ─ In Moodle                                               |
|--------------------------------------------------------------------------------------------------|
|   What question do you want?                                                                     |
|   Write it the way you'd explain it to a colleague. The assistant will ask about anything        |
|   that's unclear before it writes anything.                                                      |
|   ┌──────────────────────────────────────────────────────────────────────────────────────────┐  |
|   │ Students factorise a monic quadratic x^2+bx+c whose two roots are different random        │  |
|   │ whole numbers between -5 and 5, not zero. One answer box. If they're wrong, remind them   │  |
|   │ to look for two numbers that multiply to c and add to b.                                  │  |
|   └──────────────────────────────────────────────────────────────────────────────────────────┘  |
|   📎 Use something from my materials    e.g. "exercise 3 of Chapter 2.pdf"                       |
|                                                                                                  |
|   Save it in: [ on-demand ▾ ]     Languages: [ English ▾ ] (+ add a language)                    |
|   ▸ More options: idnumber, tags, number of random examples                                      |
|                                                                                                  |
|   Ideas: "A Venn diagram with random counts: how many students are in the shaded region?" ·      |
|          "Use Gram-Schmidt to find an orthonormal basis of a span in R^4, as one matrix" ·       |
|          "Cartesian equation of a plane through P, parallel to a given plane, plus a concept check"|
|                                                                                                  |
|                                                       Nothing is charged until you press Start.  |
|                                                                       [ Start planning ]         |
+--------------------------------------------------------------------------------------------------+
```

The example brief restates P1 (`quadratic_factoring.xml`: roots from `rand_with_prohib(-5, 5, [0])`,
distinct; its false feedback "Look for two numbers that multiply to {@c@} and add to {@b@}"). The three
"Ideas" restate P5, P3 and P2.

- **Primary:** Start planning (disabled while the box is empty: "Describe the question first").
- **No AI access (BYOK skipped):** the button reads `Add an AI key to start` and opens Settings → AI
  access in a side sheet, returning here with the text kept.
- **Starting:** goes straight to S8 with the brief as the teacher's first message.
- **Tablet:** same, single column; the options row wraps.

### S8. Plan (a conversation with a plan card)

```
+--------------------------------------------------------------------------------------------------+
| ← All questions   New: Factorise a monic quadratic                     ● Planning   [■ Stop]     |
| ◉ Plan ─ Build ─ Review ─ In your bank ─ In Moodle                                               |
|--------------------------------------------------------------------------------------------------|
|                      ┌────────────────────────────────────────────────────────────┐              |
|  You                 │ Students factorise a monic quadratic x^2+bx+c whose two … │              |
|                      └────────────────────────────────────────────────────────────┘              |
|  Planner · plans the question with you                                                           |
|  ▸ Thinking (12 lines)                                                                           |
|  Two quick questions before I write the plan:                                                    |
|  1. Should (x+2)(x−3), the same factors in the other order, get full marks? (I'd say yes.)       |
|  2. Do you want a worked solution after they answer?                                             |
|                                                                                                  |
|  ┌─ Your answer ───────────────────────────────────────────────────────────────────────────┐    |
|  │ Yes to both.                                                                            │    |
|  └───────────────────────────────────────────────────────── [ Send ] ─────────────────────┘    |
+--------------------------------------------------------------------------------------------------+
```

When the Planner has a plan ready it appears as a **plan card**, not as a wall of text:

```
|  ┌ The plan ─────────────────────────────────────────────────────────────────────────────────┐   |
|  │ What students see   Factorise x² + bx + c completely. One answer box.                      │   |
|  │ What changes        Two different whole-number roots between −5 and 5, never 0.            │   |
|  │ How it's marked     Full marks for any correct factorisation (order doesn't matter).       │   |
|  │                     Answers with decimals are refused, not marked.                         │   |
|  │ What they're told   If wrong: "Look for two numbers that multiply to c and add to b."      │   |
|  │                     Afterwards: a worked solution with the two numbers.                    │   |
|  │ Languages           English                                                                │   |
|  │ ▸ The plan as the assistant wrote it (full text)                                           │   |
|  └────────────────────────────────────────────────────────────────────────────────────────────┘  |
|   [ Build it ]     Change something: just type below.                                            |
```

The plan card rows are the Planner's own plan sections in teacher words (GOAL / STRUCTURE /
RANDOMIZATION / ANSWER TESTS / FEEDBACK / ADDITIONAL LANGUAGES, `agents/planner.py:798-801`). The
content is P1's real design, restated (ILLUSTRATIVE as a Planner output).

- **Primary:** Build it (while a plan card is showing). Otherwise Send.
- **Working:** the Run pill and the line above the reply box: "Planner is thinking…" with the live
  thinking open below the newest message (section 5).
- **Concierge first:** if the run starts with the Concierge (it does today; flag F1), its messages show
  in the same thread labelled "Concierge · finds your way around the bank", and the hand-over shows as a
  quiet line: "→ The Planner takes over for this question." No "Switch to Planner" control is shown on
  this screen; the switch stays available under the question's `⋯` menu for the rare case.
- **Error mid-plan:** see flow 9. The draft is not lost: "The plan so far is kept on this question's
  draft."
- **Tablet:** full width conversation; the plan card is full width; `Build it` sticks to the bottom.

### S9. Build (watching it work)

```
+--------------------------------------------------------------------------------------------------+
| ← All questions   New: Factorise a monic quadratic          ● Checking with STACK · 2 of 3 [■ Stop]|
| Plan ─ ◉ Build ─ Review ─ In your bank ─ In Moodle                                               |
|--------------------------------------------------------------------------------------------------|
|  THE DRAFT                                                | WHAT'S HAPPENING                      |
|  ┌──────────────────────────────────────────────────────┐ | ┌───────────────────────────────────┐ |
|  │                                                      │ | │ Building your question            │ |
|  │   (appears here as soon as a first draft passes      │ | │ ✓ Chose reference sheets          │ |
|  │    STACK's checks; you'll be able to try it)         │ | │ ✓ Attempt 1: wrote a draft        │ |
|  │                                                      │ | │ ✗ STACK found a problem (details) │ |
|  │                                                      │ | │ ✓ Attempt 2: fixed and rewrote    │ |
|  │                                                      │ | │ ◌ Checking the draft with STACK…  │ |
|  └──────────────────────────────────────────────────────┘ | │   Planner reviews it next         │ |
|                                                           | │                                   │ |
|  The draft is read-only while the assistant writes it.    | │ Author · thinking                 │ |
|                                                           | │ ┊ …the earlier error was a       ┊ │ |
|                                                           | │ ┊ variable used before it was    ┊ │ |
|                                                           | │ ┊ defined; moving wrong_ans …    ┊ │ |
|                                                           | │ [Show all thinking]               │ |
|                                                           | │                                   │ |
|                                                           | │ Usually 2 to 4 minutes.           │ |
|                                                           | │ [■ Stop]                          │ |
|                                                           | └───────────────────────────────────┘ |
+--------------------------------------------------------------------------------------------------+
```

- **Primary:** none while working (Stop is the only button, and it is not styled as primary). At a
  pause: **Continue**.
- **Steps** are the plain-words build steps already in `ui/run_status.py:66-76` ("Choosing reference
  sheets", "Writing the draft", "Putting the draft together", "Checking the draft with STACK", "STACK
  found a problem, so the Author is having another go", "The draft passed STACK's checks; the Planner is
  reviewing it"). "Attempt n of 3" is the authoring round (`MAX_ROUNDS = 3`, `agents/authoring_loop.py:114`).
- **"STACK found a problem (details)"** expands to the engine's own message, e.g. "Error(s) in
  question-variables: …" (the real format, `ground_content.md` §2.3), with a one-line plain gloss when
  we have one.
- **Pause:** a card replaces the step list's last line: "Ready for the next attempt. The Planner just
  turned on [what changed], as you agreed. [Continue]  [Stop]" (today this pause fires only after a
  settings change, `agents/planned_authoring.py:640-690`; flag F4).
- **No time-remaining countdown, no cost** (standing rule: no running cost during a run). "Usually 2 to 4
  minutes" is a fixed sentence (ESTIMATE, section 5).
- **Tablet:** the progress card goes on top as a compact strip (current step + Stop + "Show
  steps"), the draft area below.

### S10. Review (try it, check the marks, decide)

```
+--------------------------------------------------------------------------------------------------+
| ← All questions   New: Determine a cartesian equation of the plane       ● Waiting for you        |
| Plan ─ Build ─ ◉ Review ─ In your bank ─ In Moodle                                               |
|--------------------------------------------------------------------------------------------------|
|  TRY THE DRAFT AS A STUDENT                               | THE PLANNER'S REVIEW                  |
|  Example 1 [↻]   Language: English ▾                      | It passed STACK's checks on attempt   |
|  ┌──────────────────────────────────────────────────────┐ | 2. Everything in the plan is there:   |
|  │ Determine a Cartesian equation of the plane in A³(R) │ | the equation box, the concept check   |
|  │ containing the point P = … and parallel to the plane │ | with 4 shuffled options, Italian and  |
|  │ p: … Enter your answer as an equation in x, y, z     │ | English. One thing to decide below.   |
|  │ [                         ]                           │ | ▸ Thinking                            |
|  │ Concept check. Two distinct planes in space are      │ |                                       |
|  │ parallel if and only if:  [ choose… ▾ ]               │ | CHECK THESE ANSWERS (1 left)          |
|  │ [ Check answer ]                                     │ | ┌───────────────────────────────────┐ |
|  └──────────────────────────────────────────────────────┘ | │ A student with the right direction│ |
|  [Fill in correct answers] [Start again]                  | │ but the wrong constant (the plane │ |
|  ▸ Worked solution   ▸ Teacher's view                     | │ misses P) typed:                  │ |
|                                                           | │   <the test's answer, rendered>   │ |
|                                                           | │ The test said: half marks (0.5)   │ |
|                                                           | │ STACK gave:   0  (ILLUSTRATIVE)   │ |
|                                                           | │ and showed: "Not a correct        │ |
|                                                           | │ Cartesian equation of the required│ |
|                                                           | │ plane…"                           │ |
|                                                           | │ Is STACK's mark what you want?    │ |
|                                                           | │ [ Yes, that's right ] [ No, fix it ]│
|                                                           | │ [Try it in the preview ←]         │ |
|                                                           | └───────────────────────────────────┘ |
|                                                           |                                       |
|                                                           | [ Add to bank ]  (disabled: 1 left)   |
|                                                           | Ask for changes…                      |
|                                                           | ⋯ Keep as draft for later · Discard   |
+--------------------------------------------------------------------------------------------------+
```

Question text and feedback quoted from P2 (`U07.02`); the case is its real QTEST 3 ("Correct normal
direction but wrong constant (does not pass through P) - half credit"). **The mismatch (0.5 expected,
0 given) is ILLUSTRATIVE**: a card appears only when a wrong-answer test's expectation and STACK's result
differ (`agents/stack_api_client.py:220-236`), and this particular mismatch did not come from a run.

- **Primary:** Add to bank. Disabled until every card is answered, with the reason on the button:
  "Answer 1 check first". This mirrors the rule that APPROVE needs every verdict, all "intended"
  (`agents/planner.py:864-876`).
- **"Yes, that's right"** = verdict *intended*: the test is updated to what STACK did
  (`agents/qtest_confirm.py`). **"No, fix it"** = verdict *bug*: the card turns into "This goes back to
  the Author: *a student with the right direction but the wrong constant should get half marks*. [Ask for
  changes now]" and Add to bank becomes unavailable for this draft ("A marking mistake can't go into the
  bank. Ask for changes, or say it's right after all.").
- **A card whose test answer was refused by the answer box** (`invalid`, `agents/stack_api_client.py:238-242`)
  offers only "Fix the test" (no "Yes"), with the copy "STACK didn't accept this answer as typed, so
  there's no mark to agree with."
- **Ask for changes…** opens the reply box with "What should change?" and two options underneath:
  `◉ Keep this draft and change it` / `○ Start again from scratch` (= `keep_draft`, `agents/planner.py:834-840`).
- **Keep as draft for later** = PAUSE: "Saved as a draft. It stays on this question until you come back."
- **Discard** asks once: "Discard this draft? The bank keeps its current version; the draft's work is
  deleted. [Discard] [Keep it]" (ABANDON).
- **After Add to bank:** the road moves to "In your bank", a toast says "Added to your bank as version 1.",
  and the primary becomes **Download for Moodle**.
- **A failed build** (3 attempts, no pass): no Add to bank at all. The review says "It didn't pass STACK's
  checks after 3 attempts. The last problem was: *…*" with **Try again with this hint…** (primary,
  REJECT), **Keep as draft for later**, **Discard**. The Planner never offers approval of a failed draft
  (`agents/planner.py:571-574`).
- **Tablet:** review panel on top (collapsible to "1 check left · Add to bank"), the draft preview
  below; each card's "Try it in the preview" scrolls to the preview.

### S11. Edit it myself (the Moodle-like editor)

```
+--------------------------------------------------------------------------------------------------+
| ← Done editing   Bilinearity Orthonormal basis    ● Draft     ✓ Builds · tests not run [Run tests] |
| [↶ Undo] [↷ Redo]   Changes since last save: 2 ▾                    [ Save ]  Add to bank         |
|--------------------------------------------------------------------------------------------------|
|  THE QUESTION (Moodle's sections)                     | PREVIEW (follows your edits)  ⦿ live      |
|  Jump to: Variables · Text · Inputs · Marking · Feedback · Tests                                 |
|  ▸ Question variables   18 lines · random 4×4 invertible matrix                                  |
|  ▾ Question text        what students see                                                        |
|    ┌──────────────────────────────────────────────────┐ | ┌────────────────────────────────────┐ |
|    │ <p>[[lang code='it']]Sia \( V \subset \mathbb{R}^4│ | │ Let V ⊂ R⁴ be the subspace spanned │ |
|    │ \) il sottospazio generato da[[/lang]][[lang code=│ | │ by v₁ = …, v₂ = …, v₃ = … .        │ |
|    │ 'en']]Let \( V \subset \mathbb{R}^4 \) be the sub…│ | │ Use the Gram-Schmidt process, …    │ |
|    └──────────────────────────────────────────────────┘ | │ [ 4×3 matrix input ]               │ |
|    ↶ Undo here · Back to last save                      | └────────────────────────────────────┘ |
|  ▸ Input: ans1          an answer box · Matrix · teacher's answer ta1                            |
|  ▾ Potential response tree: prt_ans1   how ans1 is marked · 5 nodes                              |
|    Question value [1]  Auto-simplify [Yes ▾]  Feedback style [Standard ▾]                        |
|    ▸ Feedback variables (7 lines)                                                                |
|    ┌ Tree ─────────────────────────────┐                                                         |
|    │ (1)─F─►(2)─F─►(3)─F─►(4)─F─►(5)─F─► =0                                                       |
|    │  │T     │T     │T     │T     │T                                                             |
|    │  =1    =1    =0.5  =0.4  =0.25                                                              |
|    └───────────────────────────────────┘                                                         |
|    #  Answer test  SAns         TAns  If true: score · next   If false: score · next   Feedback  |
|    1  AlgEquiv     ans1         ta1   = 1 · stop              = 1 · node 2             ▸         |
|    2  AlgEquiv     orthonormal  true  = 1 · stop              = 1 · node 3             ▸         |
|    3  AlgEquiv     orthogonal   true  = 0.5 · stop            = 0 · node 4             ▸ T       |
|    4  AlgEquiv     col12_ok     true  = 0.4 · stop            = 0 · node 5             ▸ T       |
|    5  AlgEquiv     col1_ok      true  = 0.25 · stop           = 0 · stop               ▸ T F     |
|    [+ Add node]                                    [Delete this tree…]                           |
|  ▸ General feedback     the worked solution students see after answering                         |
|  ▸ Question note        tells random examples apart                                              |
|  ▸ Test answers (6)     answers STACK tries on every check · collapsed                           |
+--------------------------------------------------------------------------------------------------+
```

The tree is P3's (`U09.08`, `ground_content.md` §1.5): five nodes, numbered from 1 as Moodle and
`tree_dot` do (`ui/prt_editor.py:155-171`). Node 1 has no SAns in the fields file, so it shows the input
name `ans1` (`ground_content.md` §1.4). The file's own FALSESCORE 1 on nodes 1 and 2 is kept as written;
node 3's false score is shown as 0 because the file states none (STACK's default for false). Penalty
shows **0**, never "default" (parity D6 quirk).

- **Primary:** Save (filled while there are unsaved changes; "Saved" and greyed otherwise). Add to bank
  is secondary here and becomes primary once everything is saved.
- **Sections** follow Moodle and the dev UI's order: Question variables first (parity D4), every section
  collapsed with a one-line summary, qtests collapsed as "Test answers (6)" (standing rule).
- **Node row** expands to Moodle's full node block: Answer test (the 41 tests in Moodle's order,
  `ui/prt_editor.py:39-54`), SAns, TAns, Test options, Quiet; then "When true" and "When false": Mod
  (=, +, −), Score, Penalty (0), Next, Answer note (automatic note shown greyed), Feedback. Each Moodle
  label has a plain hint: "SAns: what is compared, usually the student's answer"; "TAns: what it is
  compared with"; "Answer test: how they are compared (AlgEquiv = mathematically the same)".
- **Add node / Delete node / Delete this tree** behave as `add_node`, `delete_node` and the confirmed
  delete do today (`ui/prt_editor.py:63-94`); "Delete node" says "Branches that went to node 3 will stop
  there instead." A node no branch reaches gets "⚠ Nothing leads to node 4" (`unreachable_nodes`,
  `ui/prt_editor.py:132-141`).
- **Inputs and Test answers** use the keyed forms (fixed labels, Moodle's dropdown values, "Add a line"),
  parity D7. Typing `[[input:ans2]]` in the question text adds an Input section with a note "Added an
  answer box ans2, as Moodle does" (parity D8).
- **Live validation:** the header chip is the single status: `✓ Builds` / `⚠ Doesn't build: line 4 of
  Question variables (details)` / `✓ Builds · 6 of 6 tests pass` after Run tests (= Validate, parity
  D12). The preview keeps the last good version while an edit doesn't build, with "Showing your last
  working version".
- **Undo:** global Undo/Redo (Ctrl+Z / Ctrl+Shift+Z), per section "Undo here" and "Back to last save",
  and "Changes since last save" listing them (parity D9).
- **Read-only during a build:** banner "The assistant is writing this question. You can edit when it
  finishes, or [Stop it]." (parity D3).
- **A newer draft arrives while editing:** "The assistant made a newer draft (#4). You're editing #3.
  Your unsaved edits stay until you load it. [Load #4]" (parity D2).
- **Tablet:** the preview becomes a toggle (`Form | Preview`) instead of a side panel; the node table
  shows # · Test · If true · If false, with SAns/TAns inside the expanded row.

### S12. Save and Add to bank

The first time someone presses **Save** on a question with no draft, a small one-time explainer:

```
|  ┌ Saved as a draft ─────────────────────────────────────────────────────────────────────┐      |
|  │ Your change is saved, with its own version, as a draft of this question.              │      |
|  │ Your bank's current version doesn't change until you press "Add to bank", so          │      |
|  │ colleagues and anyone downloading it still get the current one.                       │      |
|  │ ▸ What happens on GitHub? (a branch and a pull request: details for the curious)      │      |
|  │                                                [ Got it ]   ☐ Don't show this again    │      |
|  └───────────────────────────────────────────────────────────────────────────────────────┘      |
```

**Add to bank** (from S6, S10, S11):

```
|  Add this draft to your bank?                                                                   |
|  It becomes version 3, the current one. Version 2 stays in the history.                         |
|  What changed: Question text, Potential response tree prt_ans1.                                 |
|                                           [ Cancel ]   [ Add to bank ]                          |
```

- **Saving:** `Saving…` on the button, nothing else blocks. Then "Saved · just now" next to it.
- **Nothing changed:** the Save button is greyed with the tooltip "Nothing to save" (parity D13's
  "Nothing changed — nothing to save.").
- **Several drafts exist already** (an old bank with more than one open session on a question):
  "This question has 2 drafts. Which one should this go into? ◉ Draft from 30 Sep (the newest) ○ Draft
  from 12 Sep · [Save]" (parity D13 `save_needs_a_choice`; flag F5).
- **Someone else changed it:** "A colleague added a newer version to the bank 5 minutes ago (version 3).
  Your edit is based on version 2. [See what they changed] [Save mine as a draft anyway]". Add to bank
  then refuses until the teacher has looked: "Your draft would replace their change. [Compare first]".
- **Errors:** flow 9.
- **Talking to the Planner at the same time:** "Save" while a Planner conversation waits also tells the
  Planner, as a quiet line in the thread: "You edited the question by hand: Question text, prt_ans1.
  The Planner sees this with your next message." An optional "Note for the Planner" field appears under
  Save only in that case (parity D14).

### S13. Download for Moodle

```
|  ┌ Download for Moodle ─────────────────────────────────────────────────────────────────────┐   |
|  │ ⬇ factorise-a-monic-quadratic.xml  is downloading (version 2, the current one).          │   |
|  │                                                                                          │   |
|  │ To put it into Moodle:                                                                   │   |
|  │ 1. Open your Moodle's import page   [ Open my Moodle import page ↗ ]                      │   |
|  │ 2. Choose the format "Moodle XML format".                                                │   |
|  │ 3. Drop this file in, and press Import.                                                  │   |
|  │                                                                                          │   |
|  │ The file is in the full form Moodle needs, with every setting written out, so Moodle     │   |
|  │ can't fill anything in with its own defaults.                                            │   |
|  │ We never connect to your Moodle. You import the file yourself.                           │   |
|  │                                                                    [ Done ]              │   |
|  └──────────────────────────────────────────────────────────────────────────────────────────┘   |
```

- **No Moodle address yet:** step 1 reads "Paste your Moodle import page address once and we'll
  remember it: [ https://… ] [Save]  How do I find it? ▸" (the "How" shows: in Moodle, go to your course
  → Question bank → Import, then copy the address bar).
- **A draft:** "This is the draft, not your bank's current version. [Download the current version
  instead]".
- **A gitsync bank:** a note above step 1: "This bank is kept in step with Moodle by gitsync. Once you
  add a question to the bank, your Moodle administrator's gitsync run brings it in; you don't need to
  import it." The download still works for a one-off.
- **Several questions:** from S5, tick rows → `Download 4 for Moodle` makes one file (UNVERIFIED that one
  multi-question Moodle XML file is what every Moodle version imports cleanly; it is the usual format).
- **Error, the question doesn't build:** "This version has a problem STACK reports, so Moodle would
  refuse it: *…*. [Ask the assistant to fix it]".

### S14. Materials (uploads)

```
+--------------------------------------------------------------------------------------------------+
| top bar ·  Materials                                                                             |
|--------------------------------------------------------------------------------------------------|
| Your materials                                                    [ ⬆ Add files ]                |
| Notes, worksheets and exams the assistant can use when it writes your questions.                 |
| PDF, Word, LaTeX (.tex), text, images. Only you and the assistant working for you can see them.  |
|--------------------------------------------------------------------------------------------------|
| Chapter 2 - Systems.pdf        40 pages   ✓ Ready              Used in 2 questions ▸   ⋯        |
| Exam June.tex                  —          ◌ Reading… 60%                                ⋯        |
| scan_ex_sheet.pdf              3 pages    ⚠ Only images inside. [Read the images instead]  ⋯    |
| Drop files here                                                                                  |
+--------------------------------------------------------------------------------------------------+
```

- **Primary:** Add files.
- **"Used in" drawer:** "Bilinearity Orthonormal basis · the Planner read pages 3-4 on 30 Sep · the
  Author read the same pages in attempt 1." One line per (agent, question, pages, date). This is the
  "which agent saw which file" view.
- **`⋯` menu:** Make a question from this… (opens S7 with the file attached) · Rename · Delete.
- **Delete:** "Delete *Chapter 2 - Systems.pdf*? Questions already made from it are not changed. The
  assistant won't be able to see it any more. [Delete] [Cancel]".
- **Empty:** "No materials yet. Add the notes or exercise sheets you teach from, and the assistant can
  write questions straight from them: 'make a question from exercise 3 of Chapter 2'. [Add files]"
- **Errors:** "This file is bigger than the 50 MB limit." (limit ILLUSTRATIVE) · "We couldn't read this
  Word file: it may be password-protected." · "Reading stopped: the file looks damaged. [Try again]
  [Delete]".
- **Safety line under the list** (small): "Instructions written inside a file are treated as content,
  never as orders: a file can't make the assistant change your bank." (needs the code gate in flag F10.)
- **Tablet:** the pages/status columns fold under the name.

### S15. Settings

A page with a left list of five sections (tablet: a list that opens each section full width).

**AI access**

```
| AI access                                                                                        |
| ┌──────────────────────────────────────────────────────────────────────────────────────────┐    |
| │ xAI (Grok)          Added 3 Oct · last worked today        [ Test ] [ Replace ] [ Delete ]│    |
| │ Anthropic (Claude)  Added 3 Oct · ⚠ refused yesterday       [ Test ] [ Replace ] [ Delete ]│    |
| └──────────────────────────────────────────────────────────────────────────────────────────┘    |
| [ + Add a key ]   Keys are stored encrypted. Once saved, a key is never shown again, here or     |
|                   anywhere. To change one, replace it.                                           |
```

- Nothing of the key is shown, not even the last four characters (D8: never sent back to the browser).
  A key is identified by provider, date and an optional label ("School account").
- **Delete:** "Delete your xAI key? The assistant parts that use Grok will stop working until you add
  another key or pick a different model. [Delete key]".
- Metered variant: this section reads "AI access: included in your plan." with `▸ Use my own keys
  instead`.

**Assistant**

```
| How the assistant works                                                                          |
| ◉ Recommended      tested by us; uses the keys you have                                          |
| ○ Most careful     slower, costs more; for long multi-part questions                             |
| ○ Cheapest         faster, costs less; fine for short questions                                  |
| ▸ Advanced: choose the model and effort for each part of the assistant                           |
|    Concierge (finds your way around)   [ Grok 4.6 ▾ ]  effort [ low ▾ ]                          |
|    Planner (plans and reviews)         [ Grok 4.6 ▾ ]  effort [ medium ▾ ]                       |
|    Retriever (picks reference sheets)  [ Claude Haiku 4.5 ▾ ]  ⚠ needs an Anthropic key          |
|    Author (writes the question)        [ Grok 4.6 ▾ ]  effort [ low ▾ ]   ☑ on                   |
|    Prompt caching (Anthropic models): [ 1 hour ▾ ]                                               |
|    [ Back to recommended ]                                                                       |
```

The Advanced rows are the dev UI's sidebar (parity F1-F5) with today's recommended values
(`agents/agent_settings.py:225-235`) and real display names from `agents/model_registry.py`. Which models
"Most careful" and "Cheapest" map to is not decided (flag F8). Changes apply from the next turn, also
mid-run, as today.

**Languages:** "This app in: English ▾" (interface) and "New questions in: English ▾ + add a language"
(question languages). Two separate settings, because the STACK-API's own language follows a header,
not the question (`ground_content.md` §2.7; flag F9).

**Banks:** connected banks, default bank, "When I save: ◉ Keep it as a draft until I add it to the bank
(recommended, and needed if colleagues share the bank) / ○ Add it to the bank straight away (banks only
I use)". Add / remove a bank (removing only disconnects: "Your repository on GitHub isn't touched.").

**Moodle:** "Your Moodle import page: [ … ]" with the "How do I find it?" help.

### S16. Usage

```
| Usage · October 2026                                       [ This month ▾ ]  [ Download CSV ]    |
| ┌────────────────────┐ ┌────────────────────┐ ┌──────────────────────────────┐                   |
| │ Questions worked on│ │ AI cost, estimated │ │ Monthly limit                │                   |
| │ 7                  │ │ $4.10              │ │ $20 · stop new work at the   │                   |
| │                    │ │ on your own keys   │ │ limit  [ Change ]            │                   |
| └────────────────────┘ └────────────────────┘ └──────────────────────────────┘                   |
| By day      ▁▃▁▇▂▁▁▁▅▁  (bars per day; hover for the amount)                                     |
| By question                                       By part of the assistant                        |
|  Bilinearity Orthonormal basis     $1.90           Author      $2.60                              |
|  Factorise a monic quadratic       $0.30           Planner     $1.10                              |
|  …                                                 Concierge $0.25 · Retriever $0.15             |
| BYOK: "These are our estimates from the providers' price lists. Your provider's bill is the real   |
| figure."   Metered: "This is what you'll be billed for this month so far."                       |
```

All amounts are ILLUSTRATIVE.

- **Empty:** "Nothing used yet this month. Browsing, previewing and editing by hand are never charged."
- **Limits:** a monthly cap in money (BYOK: a self-imposed brake; metered: the plan's allowance). Hitting it
  never cuts an agent off mid-reply: "You've reached this month's limit. The assistant finished its
  current step and stopped. Everything is saved as a draft. [Raise the limit] [Wait until 1 November]".
  The check happens between model calls (flag F11).
- **No cost on any other screen during a run** (standing rule). A finished run's summary carries one
  quiet link: "See what this used →".

### S17. Banners and toasts (shared by all screens)

- **Top banner (blocking problems):** offline, signed out, AI key refused, STACK checker down. Red/amber
  bar under the top bar, one sentence and one button.
- **Toasts (bottom left, 6 s, also announced politely to screen readers):** "Saved", "Added to your bank
  as version 3", "Downloaded".
- **Inline errors** sit next to the thing that failed, never only in a toast.

---

## 4. The flows, step by step, with every state

### Flow 1. First visit

| Step | Screen | Empty / start | Working | Error, with a way out | Done |
|---|---|---|---|---|---|
| 1 Sign in | S1 | Welcome copy | "Signing in…" | Cancelled: "You didn't finish signing in on GitHub. Nothing was changed. [Try again]". GitHub down: "We can't reach GitHub right now. [Try again]". | Signed in as @handle → S2 |
| 2 Bank | S2 | Three cards; "Start a new, empty bank" pre-selected | "Creating *stack-questions*…" / "Checking *algebra-questions*… found 21 questions" | Name taken, no write access, app not installed on that repository ("Give the app access on GitHub ↗", returns here), repository unreachable. Each has "[Try again]" and an alternative card. | "Your bank is ready." → S3 |
| 3 AI access | S3 | Variant M: nothing to do. Variant B: provider + key | "Testing…" | Refused, no credit, model not allowed, provider unreachable ("We couldn't reach xAI to test the key. [Try again] or [Save it untested]"). | "✓ Key works." → S4 |
| 4 Ready | S4 | Summary | — | — | Make my first question (S7) or Look around (S5) |

- **Skip paths:** "Look at a sample bank first" lands on S5 in read-only mode; "Skip for now" on AI access
  lets the teacher browse, preview, hand-edit and download, with "Add an AI key to start" wherever the
  assistant would start.
- **Time budget (ESTIMATE):** 3 minutes with an existing GitHub account and an API key at hand; +3 to
  create a GitHub account; +5 to get a provider key for the first time. Metered pricing removes the last.
- **Returning mid-setup:** the wizard resumes at the first unfinished step.

### Flow 2. Browse a bank and preview a question

1. **S5** lists the bank. Filter by topic (folder), status (In bank / Draft / New), language, tags; search
   matches title, idnumber, tags and folder.
2. Click a question → **S6**. Nothing is sent to any agent; nothing is billed; no draft is created
   (standing rule). The assistant panel shows its empty box.
3. **Try it:** type an answer → validation appears under the box after a short pause (STACK's own
   `/validate`, debounced ~1 s in the vendored script, `ground_content.md` §2.2) → Check answer → verdict
   and feedback. `Fill in correct answers`, `Start again`.
4. **Random examples:** `Show another example`, or the `Example 2 of 5 ▾` menu when the question lists
   its variants. The example number carries over to the next question you open (parity E4).
5. **Versions:** the version menu (S6). An older version is shown with an orange "not the current one"
   bar. "Make this the current version again" saves it as a new draft version (flag F3).
6. **Teacher's view** (collapsed): seed, note, teacher's answers and their marks.

States: loading (skeleton then "Preparing the question…"); empty bank (S5 empty state); question that
doesn't build (S6 error); checker down (banner + inline); a bank that changed on GitHub ("Updated 2 min ago
↻": the list is refreshed when you come back to the tab and on ↻, and versions are always read fresh,
parity B3).

### Flow 3. Ask the assistant for a new question (plan, build, review)

1. **Describe** (S7). `Start planning`.
2. **Plan** (S8). The Planner asks what it needs, then shows the plan card. The teacher answers in the
   reply box or presses `Build it`. Changing something after a plan card: type it; the card is replaced
   by the new one, and the old card folds to "Earlier plan (replaced)".
3. **Build** (S9). Steps tick; thinking streams; Stop is always there. If a pause comes, `Continue`.
4. **Review** (S10). Try the draft; answer the check cards; `Add to bank`, `Ask for changes…`, `Keep as
   draft for later`, `Discard`.
5. **Ask for changes** sends the teacher's words as feedback and starts the next build round (back to
   S9; the road's "Build" step lights up again with "round 2").
6. **Add to bank** → S6 with the question in the bank and **Download for Moodle** as the primary.

States per step:

| Step | Empty | Working | Error, way out | Done |
|---|---|---|---|---|
| Describe | Box with placeholder and three ideas | "Starting…" | No AI access → side sheet to add a key, text kept | → Plan |
| Plan | Teacher's first message only | "Planner is thinking…" + live thinking; Run pill | Run crashed / key refused / network: flow 9; "The conversation so far is kept. [Start again from here]" | Plan card, `Build it` |
| Build | "The draft appears here as soon as a first version passes STACK's checks" | Steps, thinking, attempt n of 3 | STACK problem → next attempt (normal, not an error); 3 failed attempts → review in "didn't pass" form; checker down → flow 9 | "Passed STACK's checks. The Planner is reviewing it…" |
| Review | — | "Planner is reviewing…" | "No, fix it" on a card → Add to bank blocked, `Ask for changes` primary | Added to bank (toast, road moves on) / Kept as draft / Discarded ("Discarded. The bank wasn't changed.") |

**From an existing question** (S6 assistant box): the same flow, starting at Plan with the question already
open. The first message carries "You're looking at *Factorise a monic quadratic*, version 2 (current)" as
a quiet line, the parity B5 selection note.

### Flow 4. Edit by hand

1. On S6, `Edit it myself` → S11. The preview moves right and follows edits (live, on by default; a toggle
   turns it off and shows `Update preview`, parity D10/D11).
2. Open a section; edit. The header chip says whether it builds. `Run tests` runs the question's test
   answers through STACK (Validate).
3. PRT: change a node's score, next node or feedback in its row; `+ Add node`; delete a node; the tree
   redraws.
4. `Undo` / `Redo` / per-section "Back to last save".
5. `Save` (S12) → a draft version. `Add to bank` when ready.
6. `Done editing` → back to S6. With unsaved changes: "You have 2 unsaved changes. [Save] [Keep editing]
   [Throw them away]".

States: empty question ("This question has no content yet. Start with the question text."); a section
that can't be shown as a form ("This tree is written in a way the form can't show. Edit it as text
below; the preview still works.", parity D6 fallback); doesn't build (chip + last good preview);
tests running ("Running 6 test answers…"); tests failed ("2 of 6 test answers got a different mark than
expected. [Show]"); read-only during a build; checker down ("We can't check right now. Your edits are
kept; Save still works.").

### Flow 5. Save and export to Moodle

1. **Save** = a new version of the question's draft, in the bank's repository. First time: explainer (S12).
2. **Add to bank** = the draft becomes the current version. Confirmation names the version number and the
   changed sections.
3. **Download for Moodle** (S6 primary) → the file downloads to the teacher's computer (not a server
   folder, parity finding 8) in the expanded import-safe form, and S13 shows three numbered steps with
   `Open my Moodle import page ↗`.

States: saving / saved / nothing to save / several drafts / newer version by someone else (S12); no
Moodle address yet; gitsync bank note; a draft vs the current version; question doesn't build (S13).

### Flow 6. Materials

1. `Add files` (or drag in) → each row shows "Uploading 40%" → "Reading… 60%" (text extraction and
   indexing) → "✓ Ready". The page can be left; reading continues.
2. **Use as context:** in S7 or the S6 assistant box, `📎 Use a file from Materials` → pick the file → the
   message gets a chip "Chapter 2 - Systems.pdf" and the teacher writes "make a question from exercise 3".
   A row's `⋯ → Make a question from this…` does the same from Materials.
3. **What the assistant saw:** in the conversation, a quiet line "Planner read *Chapter 2 - Systems.pdf*,
   pages 3-4". In Materials, "Used in" lists every (agent, question, pages, date).
4. **Delete** with one confirmation (S14).

States: empty; uploading; reading; scanned-only PDF (offer to read the images, UNVERIFIED capability:
flag F10); unsupported type ("We can't read .pages files. Export it as PDF and add that."); too big;
failed; "Exercise 3 wasn't found in this file. The assistant read the whole file instead and will ask
you which exercise you meant." (the Planner asks; the UI just shows its message).

### Flow 7. Settings

1. **AI keys:** `+ Add a key` → provider, key, Test (states as S3) → Save. `Test` on an existing key →
   "✓ Works" / "✗ Refused today". `Replace` → paste the new one → Test → Save. `Delete` with confirmation.
   A key is never shown again.
2. **Assistant:** preset radio; `Advanced` for per-agent model and effort, Author on/off, prompt caching.
   A model whose provider has no key shows "⚠ needs an Anthropic key [Add one]" (parity F3, without
   ".env").
3. **Languages, Banks, Moodle** as in S15.

States: saving ("Saved" inline, no page reload); a change during a run ("Applies from the assistant's next
step"); error ("Couldn't save your settings. [Try again]"); reset ("Back to recommended").

### Flow 8. Usage

As S16. Data per day, per question, per agent (and per model in a hover). BYOK: "estimated". Metered:
"to be billed". Limits: a monthly cap, plus a warning at 80% ("You've used 80% of this month's limit")
shown **between** runs, as a banner on the next page load, never as a running counter during one.

### Flow 9. Errors and edge states

Every message: what happened, whether anything was lost, one button that helps.

| Situation | Where it shows | Copy | Way out |
|---|---|---|---|
| **AI key refused** (mid-run) | Conversation + banner | "xAI refused your key, so the assistant stopped. Nothing was lost: the draft so far is saved." | [Fix the key] → Settings → AI access, then [Carry on] resumes the question |
| **Out of credit** | same | "The xAI account behind your key is out of credit. Add credit on xAI's website, then carry on." | [Open xAI ↗] [Carry on] |
| **Provider busy / rate-limited** | Conversation | "The AI service is busy, so the assistant is waiting a moment and trying again." (a retry, not an error) → if it still fails: "The AI service is still too busy. Try again in a few minutes." | [Try again] |
| **Metered limit reached** | Conversation + banner | S16 copy | [Raise the limit] |
| **STACK checker down** (preview) | Inline in the preview | "The question checker isn't answering right now. Your questions are safe. We'll try again by ourselves." | [Try now] |
| **STACK checker down** (build) | Build card | "The assistant can't check its draft because the question checker isn't answering. It stopped here; the draft is saved." | [Carry on when it's back] |
| **Bank save failed: no permission** | Save button area | "We couldn't save to *Linear algebra*: your GitHub account can read it but not change it." | [Download your version] (keeps the work) · [How to get access] |
| **Bank save failed: GitHub unreachable** | same | "We couldn't reach GitHub to save. Your changes are still here in this page." | [Try again] [Download your version] |
| **Bank save failed: someone saved first** | S12 | "A colleague added a newer version…" | [See what changed] [Save mine as a draft anyway] |
| **App access removed on GitHub** | Banner | "This app can no longer reach *Linear algebra*: its access was removed on GitHub." | [Give access again ↗] |
| **Run crashed** | Conversation | "Something went wrong inside the assistant, and it stopped. Everything saved before this stays in the draft." + `▸ Technical details` (folded) | [Carry on from here] [Start a new conversation] |
| **Reply cut off / empty reply** | Conversation | "The assistant's reply grew too long and was cut off. Starting again usually works; asking for a smaller change at a time helps." | [Try again] |
| **Network lost mid-run** | Top banner | "You're offline. The assistant keeps working on our side; you'll see everything when you're back." Stop is disabled with "Stop needs a connection". | Automatic reconnect; [Try now] |
| **Page refreshed mid-run** | — | The run is still running (D11). The page reopens on the same question and catches up from where it was; a quiet line: "Reconnected. Nothing was missed." | — |
| **Server restarted mid-run** | Conversation | "The assistant was interrupted by an update on our side. Everything up to the last saved draft is kept." | [Pick up where it stopped] (resumes the question's draft, `ground_single_user.md` §3) |
| **Two tabs, same run** | Both tabs | Both show the same live conversation. Either can reply or press Stop. A reply typed in one appears in the other. | — |
| **Two tabs, same question in the editor** | Second tab | "This question is open for editing in another tab. To avoid two different versions, edit in one place." | [Edit here instead] (the other tab turns read-only with "Editing moved to another tab") · [Just look] |
| **Signed out (session expired)** | Modal | "You've been signed out. Sign in again to carry on; nothing on this page is lost." | [Sign in with GitHub] (returns to the same page, unsaved edits restored from the browser) |

---

## 5. A build, minute by minute

A typical new-question build, from `Build it` to the review. Times are ESTIMATE: a model call takes a
median 13.4 s and p90 43.9 s (measured over 539 real calls, `ground_single_user.md` §3); a STACK check
takes 0.2-1.4 s (measured, `ground_content.md` §2.4). This walk-through has one failed attempt, which is
the honest common case. Copy is what the screen says.

| Time | Run pill (top bar) | Build card (S9) | Thinking area | Draft area |
|---|---|---|---|---|
| 0:00 | `● Starting the build [■ Stop]` | "Building your question" · ◌ Choosing reference sheets | (empty: the Retriever's replies are hidden, parity C3; its step line is enough) | "Appears here as soon as a first version passes STACK's checks" |
| 0:08 | `● Writing the draft · attempt 1 of 3` | ✓ Chose 3 reference sheets (names on hover) · ◌ Writing the draft | **Author · thinking (live)**: a 6-line box pinned to the newest line, the whole text scrollable (parity C5) | same |
| 0:50 | `● Putting the draft together` | ✓ Attempt 1: wrote a draft · ◌ Putting it together | thinking box folds to "Author thought for 42 s ▸" | same |
| 0:52 | `● Checking with STACK` | ◌ Checking the draft with STACK… | — | same |
| 0:53 | `● Writing the draft · attempt 2 of 3` | ✗ STACK found a problem ▸ ("Error(s) in question-variables: …") · ◌ The Author is having another go | new live box: "Author · thinking (live)" | same |
| 1:40 | `● Checking with STACK` | ✓ Attempt 2: fixed and rewrote · ◌ Checking… | folded | same |
| 1:42 | `● The Planner is reviewing it` | ✓ Passed STACK's checks (5 test answers) · ◌ The Planner is reviewing the draft | **Planner · thinking (live)** | **the draft appears**, interactive, with a blue badge "Draft · not checked by you yet" |
| 1:42-2:30 | same | same | Planner's thinking streams | the teacher can already try it |
| 2:30 | `● Waiting for you` (no Stop; menu: End this conversation) | card is replaced by the Review panel (S10): Planner's message + check cards | Planner's thinking folded under its message ("▸ Thinking") | stays |
| 2:30-4:00 | `● Waiting for you` | — | — | teacher tries it, answers cards, presses Add to bank |
| ~4:05 | `● Adding to your bank` | "Adding to your bank…" | — | — |
| ~4:10 | pill disappears | toast "Added to your bank as version 1" | — | S6, primary: Download for Moodle |

**Thinking, visible but calm.** Every agent's thinking shows in the conversation (standing rule): live
while it streams, in a fixed-height box that follows the newest line, then folded under that agent's
message as "▸ Thinking". Folded logged thinking opens fully on click (the dev UI cuts it at 800
characters, parity C4; the web app can show it all behind the fold). Author replies are reduced to their
human part (parity C3), never the full XML. Every message carries a small agent label: "Planner · plans
and reviews", "Author · writes the question", "Concierge · finds your way around", so the four roles are
visible without being a topic.

**Stop at any moment.** One click, no confirmation (an accidental Stop costs nothing but a restart, while
a slow Stop costs money). The pill turns into `◌ Stopping…` (a STACK check or git step finishes first,
`agents/app_service.py:210`), then the conversation says: "Stopped. Nothing more runs or is billed. Any
draft saved before stopping stays on this question. [Carry on] [Start a new conversation]" (parity C10).
If the stop takes more than 10 s: "Still stopping: waiting for GitHub to answer" (ESTIMATE threshold).

**Continue.** When the pipeline pauses before a build round, the build card's last line becomes a card
with one primary button, `Continue`, and `Stop` beside it. The reply box is hidden (parity C7: the box
asked for text nobody read).

**The review.** As S10. The Planner speaks first in two or three sentences, then the cards, then the
decision buttons. The teacher's decision is a button, not free text (flag F2).

---

## 6. Key components (design-system seed) and visual tone

### Components

| Component | Used in | Notes |
|---|---|---|
| **TopBar** with BankSwitcher, PlaceTabs, NewQuestionButton, RunPill, HelpButton, AvatarMenu | everywhere | RunPill carries Stop; it is the one control on every screen while anything runs. |
| **RoadBar** (Plan · Build · Review · In your bank · In Moodle) | S6-S10 | Steps are links when reachable; current step bold with a dot; never a progress percentage. |
| **PrimaryButton / SecondaryButton / QuietLink / DangerButton** | everywhere | One PrimaryButton per view, enforced by review. |
| **StatusBadge**: In bank (green) · Draft (amber) · New (blue) · Not current version (orange) · Your unsaved edit (violet) | S5, S6, S11 | Matches parity E6's colours; text always present. |
| **QuestionRow** | S5 | title, idnumber, languages, status, hover tags, tick for bulk download. |
| **StudentPreview** (STACK render in sandboxed iframes, via our proxy) | S6, S10, S11 | ExampleMenu, LanguageMenu, Fill in / Start again / Check answer, Verdict (Correct / Partially correct / Incorrect + mark), WorkedSolution and TeacherView folds, crossfade on change. |
| **AssistantPanel**: Composer (with MaterialChip), MessageBubble (agent label), ThinkingBox (live / folded), StatusLine (quiet), PlanCard, BuildCard (StepList + attempt counter), PauseCard, ReviewPanel (CheckCard ×n + DecisionBar) | S6-S10 | The conversation is one component tree; only the cards change. |
| **CheckCard** | S10 | answer tried (rendered), test's expectation, STACK's mark and feedback, Yes / No / Fix the test. |
| **EditorSection** (collapsible, summary line, plain hint, Undo here, Back to last save) | S11 | |
| **CodeField** (CAS / CASText highlighting: `[[…]]`, `{@…@}`, LaTeX, HTML) | S11 | Replaces the overlay hack (parity D5). |
| **KeyedForm** (Input, Test answer) | S11 | fixed labels, Moodle dropdown values, "Add a line". |
| **PrtEditor**: PrtSettings, PrtTree (SVG, numbered from 1, T/F labelled), NodeTable, NodeDetail, AddNode, DeleteNode, DeleteTree | S11 | Tree and table are two views of one model; the table is the accessible one. |
| **BuildChip** (Builds / Doesn't build / tests pass) | S11 | single status for the editor. |
| **Dialog / Sheet / Toast / Banner** | everywhere | |
| **SetupStepper** | S1-S4 | |
| **KeyRow** (provider, label, dates, status, Test/Replace/Delete) | S3, S15 | No key characters, ever. |
| **PresetPicker** + AgentModelRow | S15 | |
| **MaterialRow** (progress, status, Used in) | S14 | |
| **UsageTiles, DayBars, BreakdownTable** | S16 | Charts follow the `dataviz` method when built. |

### Visual tone: professional but not too serious

- **Colour.** Warm off-white page (`#FAF9F6`-ish) and white cards; ink text (near-black blue, ≥ 12:1 on the
  page); **one accent** (a deep teal) for primary buttons and links; status colours used only with text:
  green (in bank, correct), amber (draft, partially correct), red (problem, incorrect), blue (new,
  information), violet (your unsaved edit). Dark mode with the same roles. Exact values belong in the
  token file, checked for contrast there.
- **Type.** One humanist sans for the UI (e.g. Source Sans 3 or Inter, from Google Fonts), 16 px base,
  1.5 line height; a monospace (e.g. JetBrains Mono) only in the editor's code fields; maths in MathJax
  as STACK renders it. Headings sentence case, never all caps except the small section labels ("TRY IT
  AS A STUDENT").
- **Density.** Comfortable by default: 8 px grid, 16-24 px gaps, generous click targets. The editor is
  denser (Moodle-like) and has a "Compact" toggle. One accent button per view keeps the eye on the next
  step.
- **Voice.** Second person, short sentences, verbs on buttons ("Add to bank", not "OK"). Friendly but not
  cute: no exclamation marks in errors, no mascots. Agent names appear as plain labels, no avatars beyond
  a small initial.
- **Motion.** Crossfade on preview changes (parity E3), a gentle pulse on the RunPill's dot while working,
  nothing else moves. All of it off under `prefers-reduced-motion`.

---

## 7. Accessibility (WCAG 2.1 AA)

- **Keyboard.** Everything reachable by Tab in reading order; visible focus ring (3 px accent outline,
  ≥ 3:1 against both backgrounds). Shortcuts, all listed under "?": `N` new question, `/` search, `Ctrl+Enter`
  send, `Ctrl+S` save, `Ctrl+Z`/`Ctrl+Shift+Z` undo/redo, `Esc` closes a dialog. **Stop has no
  single-key shortcut** (too easy to hit), but is the first focusable element after the top bar's places
  while a run works, and `Alt+.` triggers it (ESTIMATE that it collides with nothing common).
- **Skip links:** "Skip to the question", "Skip to the assistant".
- **Live regions.** The **status line** ("Checking the draft with STACK…") is `aria-live="polite"` and
  changes only at step boundaries. **Streaming thinking is NOT a live region** (token-by-token speech is
  unusable): it is `aria-live="off"` with a "Read the latest thinking" button, and each finished message is
  announced once ("Planner replied"). Errors use `role="alert"`. Toasts are polite and stay until
  dismissed when they contain a button.
- **Focus management.** When the review arrives, focus moves to the review heading (announced: "The draft
  is ready for review. 1 answer to check."). When a dialog closes, focus returns to the button that opened
  it. Nothing moves focus while the teacher is typing (lesson from parity A6: never redraw a box being
  typed in).
- **Contrast.** Text ≥ 4.5:1, large text and UI components ≥ 3:1, in both themes. Status never by colour
  alone: every badge has a word, T/F edges in the tree carry the letters T and F (as `tree_dot` already
  does, `ui/prt_editor.py:163-170`).
- **The PRT tree** is an SVG with `role="img"` and a text summary ("5 nodes. Node 1: if true, mark 1 and
  stop; if false, go to node 2…"); the node table is the full accessible equivalent.
- **The STACK preview** runs in iframes that each get a `title` ("Question: Factorise a monic quadratic";
  STACK-JS iframes carry a title already, `ground_content.md` §2.2). MathJax's assistive MathML stays on.
  Parsons (drag to order) also works by double-click, which STACK's own text offers ("Double-click on the
  blocks…", P6); a keyboard path inside STACK's Parsons widget is UNVERIFIED and outside our control.
- **No time limits** anywhere. A paused run waits indefinitely.
- **Zoom/reflow:** usable at 200% zoom; at 400% (320 CSS px) the layout falls back to the tablet single
  column. The editor is the one view that needs horizontal room; at that width its node table scrolls
  horizontally inside its own box (permitted for data tables under SC 1.4.10).
- **Language:** the interface sets `lang`; question text inside `[[lang]]` blocks is rendered by STACK
  with the language the teacher picked, and the iframe gets the matching `lang` (UNVERIFIED that STACK's
  render marks it).

---

## 8. What this concept is deliberately bad at

1. **Power users with big banks.** No bulk edit, no multi-select beyond download, no side-by-side
   comparison of two questions, no "work on five questions in one sitting" (the Concierge can do it today
   in one conversation; this UI frames one question at a time). Michele's own Trieste workflow (17
   questions reviewed in rounds) would feel slow here.
2. **Running several builds at once.** One run per user at a time is the mental model; a second
   "New question" while one is building asks "The assistant is still building *X*. Wait, or stop it?"
3. **Fine control per run.** Models and effort live in Settings → Advanced, not next to the Send button.
   A user who changes models between rounds will find it two clicks away.
4. **Git people.** Branches, PRs and issues are hidden behind "draft" and "Add to bank". Colleagues who
   review on GitHub get a link, not a first-class review screen. Issues are not shown at all. A bank with
   several open drafts per question needs an extra choice the simple model does not explain well.
5. **The Concierge's bank administration** (rename, move, delete files, merge directly, look up issues) is
   not offered in the teacher UI. It is reachable only by talking to the Concierge, and some of it should
   be removed for safety (flag F10).
6. **Speed for experts.** The wizard, the plan card and the review checklist add clicks a confident STACK
   author doesn't need. There is no "skip the plan, just build it".
7. **Small screens.** Designed for desktop and tablet; a phone gets read-only browse and preview at best.
8. **Teachers without GitHub.** D7 makes GitHub the door. For a teacher who has never heard of it, that
   is the biggest single risk to the 20-minute promise (flag F7).
9. **Teaching STACK.** The hand editor explains labels but does not teach how to design a PRT. A teacher
   who outgrows the assistant has to learn STACK elsewhere.
10. **Cost awareness during a run.** By rule there is no running cost; a careful teacher only sees cost
    afterwards in Usage.

---

## 9. Flags (problems with decided items, risks, things I could not verify)

- **F1. No direct "Planner on a new question with this brief" entry.** S7 sends the brief and expects the
  Planner. Today a run starts with the Concierge, which finds or creates the question before handing over
  (`agents/app_service.py:240-253`; `NavigationRequest(bank_name, relative_path, agent)`,
  `agents/navigation_request.py:85-107`, needs an existing path). The concept shows the Concierge's
  messages in the same thread, which works, but costs a Concierge turn. A server entry point that reserves
  the path and opens the Planner directly would remove it (related: TODO.md:58).
- **F2. Review buttons vs the Planner's judgement.** The review decision is a Planner tool call made from
  the conversation (`submit_review_decision`, `agents/planner.py:817-909`), with `qtest_verdicts` required
  for APPROVE/REJECT. Buttons can either send fixed text (the Planner may still ask a follow-up, which
  breaks the checklist feel) or call a structured endpoint that records the decision (a code change, and
  the Planner still writes `final_description`). Either way, the "one obvious button" depends on the
  backend accepting a structured decision. Not decided here; needs Michele.
- **F3. "Add to bank" for hand edits and "Make this the current version again" need new actions.**
  Today a hand edit commits to a branch and opens a PR (`agents/app_service.py:608-636`); merging happens
  only through Planner APPROVE or the Concierge's `merge_branch_to_main`. The "Add it to the bank straight
  away" setting (S15) would also be new. On a gitsync bank, merge semantics need checking (UNVERIFIED).
- **F4. "Pause between build rounds" is not what the pipeline does.** `build_round_pause` fires only when a
  setting changed before a round (`agents/planned_authoring.py:640-690`); otherwise rounds run straight
  through. There are also two kinds of round: authoring attempts (up to 3, `agents/authoring_loop.py:114`)
  and Plan↔Build↔Review rounds (`agents/planned_authoring.py:1225`). The concept shows Continue only where
  the pipeline pauses. A pause after every round would add a confirmation the memories warn against
  ("reduce confirmation loops"); if Michele wants it, it is a backend change.
- **F5. "One draft per question" is a simplification.** Old banks can have several open sessions on one
  question (parity D13 `save_needs_a_choice`). The concept shows a choice only then; a cleaner rule
  (one open draft per question, enforced) would be a product decision.
- **F6. Hiding git weakens nothing technically but changes the collaboration story.** Colleagues sharing a
  bank today review PRs on GitHub. "Draft" hides that a PR exists; the "Show on GitHub" link is the only
  bridge. Issues are not shown at all.
- **F7. D7 (GitHub login) is the steepest step for this audience.** Not reopening it, but flagging: a
  teacher with no GitHub account must create one and install a GitHub App inside the 20 minutes.
  Creating a new repository through a GitHub App on the user's personal account needs the right
  permissions; whether the App's user token can do it is UNVERIFIED. Forgejo later keeps repo-agnosticism
  but does not lower this step.
- **F8. Model presets and BYOK are not model-agnostic yet.** Today's recommended set needs two providers
  (Grok for three agents, Claude Haiku for the Retriever, `agents/agent_settings.py:225-235`), and only the
  Anthropic key is per-session; every other provider's key comes from the server environment
  (`ground_parity.md` finding 6; `agents/backend_router.py:79-84`). A BYOK onboarding built "Anthropic first"
  would weaken model-agnosticism. The concept requires presets computed from the keys a user has, and
  per-provider keys. Which models "Most careful" and "Cheapest" map to is undecided.
- **F9. The question's language and the STACK-API's language are separate.** The API picks its language
  from `Accept-Language` (a German browser shows the Italian block of an it/en question,
  `ground_content.md` §2.7). The proxy must set it; the concept's two language settings depend on that.
- **F10. Materials are an injection path.** D9 puts teacher-uploaded text in front of agents that can,
  through the Concierge, write, delete and merge on `main` with only a prompt guard
  (`ground_single_user.md` B8). The S14 promise ("a file can't make the assistant change your bank")
  is only true with a code-level gate or with those tools removed from the hosted product. Reading
  scanned PDFs (OCR) is UNVERIFIED as a capability.
- **F11. Limits need a check between model calls.** "Stop at the limit after the current step" needs a
  quota check at the same point Stop is checked (`agents/run_control.py:70`, `check_stop`). Usage today is
  written to a shared CSV that loses rows silently (`ground_single_user.md` A8, C1); metered billing needs
  the database rows first.
- **F12. The sample bank can't be the reference files as they are.** They are compact XML, use penalty 0.1
  and follow-through 0.5, and U09.08's general feedback likely shows undefined `e1, e2, e3`
  (`ground_content.md` §1.4). A sample bank needs import-safe, house-rule copies.
- **F13. Detecting a gitsync bank automatically is new.** Today the layout is declared in
  `question_banks.json`. S2 proposes detecting `top/` with flat `.xml` files; a wrong guess would read the
  wrong folder (CLAUDE.md: "a call site that resolves only a bank's path silently reads the wrong folder").
  Safer: detect, then ask the teacher to confirm.
- **F14. "Question bank" collides with Moodle's own question bank.** The concept keeps the word and
  explains the difference once. An alternative name ("question library", "collection") is a choice for
  Michele.
- **F15. Importing existing Moodle XML into a bank** (S5 empty state) is not in the parity list and is new
  work (expand to import-safe on the way in).
- **F16. Run survival needs the hosted run registry.** "Page refreshed mid-run: nothing missed" and "Two
  tabs, same run" depend on D11's server-side run registry and persisted events (`ground_parity.md` §3
  items 1-2; today a reload is a new session, parity G). Until then those rows of flow 9 are aspirations.
- **F17. Stop is cooperative.** A git subprocess has no timeout and can't be interrupted
  (`ground_single_user.md` B1). The UI's "Still stopping: waiting for GitHub" covers the wait, but a hung
  git call would leave the pill in "Stopping…" for good until the subprocess gets a timeout.
- **F18. Preview fidelity.** The preview differs from Moodle in places (matrix inputs in a set stack
  vertically, STACK's `styles.css` not vendored; TODO.md:55). A teacher-first product leans hard on "try
  it as a student"; any visible difference from Moodle will be read as a bug.
- **Not verified in this concept:** every time and money figure marked ESTIMATE or ILLUSTRATIVE; the check
  card's 0.5→0 mismatch; which seed yields x² − x − 6; whether one multi-question XML file imports cleanly
  into every Moodle version; STACK's Parsons keyboard support.
