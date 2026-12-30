# What to work on next

The round's first page to read. Worst for a newcomer first. Delete a line when it is measured as fixed.

## Measure rounds by tasks fully done (since 2026-12-30)

The averages of the scores barely move (simple 2.9, 3.0, 3.2 over three days) while the tasks do. Last round: T01, T02 and T17 done; T20 and T31 half-way.

- **The careful road is still too long** (T20, T31): 1 minute for the plan, 3 to 10 for the build, and nobody says how many rounds are left.
- **A small change to the plan makes the Planner write it all again**, and on Haiku something else gets lost or garbled (T31: a rule dropped, a hint pasted
  into the marking). `save_plan_draft` takes `edits` for this; Haiku still sends the whole plan.
- **The questions are not measurably better** than two days before (log of 2026-12-30): each fault found becomes a check. Still to do: a form test too strict for a
  right answer (EqualComAss on a polynomial), a list where a set is meant, feedback that isn't true of the answer typed.
- **Several variants side by side** (T20 and T31 asked): there since that morning, under the preview; not seen by a tester yet.

## What the suspicious STACK expert still finds (2026-12-30; T31, T32, T08)

- **A finding has no link to the variants it is about**, and nothing sets apart what the AI thinks from what STACK answered, beyond the words.
- **The plan isn't compared with the tree that was built** (T31). The tree itself is under every preview now, *How it is marked*.
- **The report of an analysis** doesn't list the answers it tried and their marks ("no sign it was run", T32); its counts and layout move while one reads.
- **The browser's Back** did nothing with the cursor in the chat box (once, T28), and a Quick draft stopped half-way leaves nothing in In progress.
- Improve's differences don't show the question tests (T29).
- **"Improve" or "Change with the AI"?** The difference isn't said where the two buttons are.
- **In a set** (T08): "stop this one, put a simpler one in its place" added one instead of replacing it; what was put right came back wrong two changes
  later, and words for the whole set had to be said again; the box at the foot covers part of an open question.
- **The file for Moodle**: the questions can't be put in another order, nor some of a set chosen (T08); questions brought in look like copies of ones
  with the same titles, and no word on their pictures (T28).
- **Settings in the browser** (T23): pages that only say "desktop app"; the models and the spending can't be seen there.
- **An analysis's report** moves while it is being written, and has no table of every answer the AI tried (T32).
- **A point typed as an equation**, `(x=2,y=-1)`, got 0 with feedback that contradicts itself (T08).
- *In progress* counts a set's questions later than the set's page does, and has to be reloaded (T15). The overview's *Latest changes* look like links and aren't.
- **A plan shows raw maths**, `x^2`, in its descriptions (T31).

## Where the second round stands (2026-12-29, evening)

The aim: the first testers outside IDEMS, university lecturers who already use STACK. Watch these tasks: T17 (clicks),
T27 (Improve), T28 and T29 (their own questions in and out of Moodle), T30 (an app just installed, empty, no AI).

- **Quick on Haiku** takes 1 to 2 minutes, and up to 4 when STACK refuses a try. The page now shows each step and a clock.
- **Choosing a way of working**: "Small steps, small models" still puzzles people who don't know what a model is.
- **"variant"** is not explained where it first appears.
- `webapp/web/e2e/break_test.py` tries to lose work on purpose: run it after any change to saving.

## Where the first big round stopped (2026-12-28)

What was done and why: `PROJECT_LOG.md`, the entries of that day; every run's numbers: `rounds/2026-12-28.md`. The
version before it all: the tag `prima-del-grande-giro`, on Michele's computer. To go on: run `improve-stacker`,
starting here.

- **The exacting author (T08) is the weakest place**: 2 out of 5 for simple. Several questions are now a set on one page
  (2026-12-29), and what that tester found in it was put right the same day; see the last T08 in the scoreboard.
- **STACK's own "Correct answer, well done."** and the way decimals are typed clash with a teacher's taste (T08). In a set, saying it once
  changes every question (2026-12-29; seen working in one run, and made surer after the next). For a whole bank, a setting or a rule: Michele's to choose.
- **Ben Davies's way (T13)** can be chosen in the browser since the evening's testers, and one question on completing
  the square was planned and built with it from the browser. The tester chose it and left while his planner was thinking, with no
  word on how long it takes: two to three minutes, and the plan is long.
- **An unworked fraction such as (9-7)/63** gets full marks where lowest terms are asked. Fixed on 2026-12-29 in what Small steps and the short
  form make; the AI author of Deep still has to be tried on it.
- **A review can go back to Build by itself**, and the raw thinking text is read as an error (T11).
- **Lightning that has to mend takes twice as long** (80 to 120 seconds against 40). To try: show the question as soon
  as STACK builds it, and mend it while the person looks.
- **T12, a pipeline of one's own**: partly, three times. Add an assistant is at the top and was found (2026-12-29). They also couldn't tell Rules, Instructions
  and a pipeline of one's own apart, and wanted to see a rule at work without a run of 3 to 10 minutes.
- **The whole form** (All the fields, Edit) still has five buttons; the short form and a draft's page have the ones that matter (T17, 2026-12-29).
- **The report of an analysis** was rewritten to be sent on (2026-12-29), after T05; not tried by a newcomer yet.
- **The chat opens by itself** beside a box that does the same thing (T17: "which of the two?").
- **A graph with a point to drag** (T08): Quick on Haiku made a right one on 2026-12-30; not seen by a tester in a set yet.
- **What a colleague left unfinished** (T16) is in three places: In progress, Issues, the latest changes.
- **The closing check on the recommended models** (`teamstand --ai recommended`) was one set of three by Lightning: 41
  seconds, $0.31, all three working. The long road and a batch were tried on Haiku only.
- **The browser's tab crashed three times** on a long Lightning run ("Page crashed", Chrome with no window), the fraction
  questions above all, and never when watched: 400 formulas, 24 pages and a whole run with a probe went well. The
  computer was short of memory. If it comes back, look at the MathML of a question being replaced while it is drawn.

## Known, not fixed

- "Add to bank" takes about 15 to 30 seconds, now in the background: a box in the corner says when it is in (2026-12-30).
- **The models added on 2026-12-30** (Fable 5.2, GPT-6.3 Astra, Grok 4.7, and OpenRouter's Gemini, Mistral, Kimi, GLM, DeepSeek, Qwen) have not
  made a question yet. One Quick question each would say which can be trusted.
- **Small steps can write a matrix with no name** ("Let [matrix] and [matrix]"), or a number the student was never told (2 of 7 unseen plans, 2026-12-30).
- The categories of the question list start closed (Michele, 2026-10-08): two runs of T16 expected to see the questions. His to decide, for a small bank.
- Words not understood: Planner, Coordinator, Issue, sub-issue, PRT, node, "Form only", "Silent marks", "Careful / Quick / Small steps", "Never reviewed", "Community question", "Build 1, attempt 1 of 3".
- After a restart, a finished question is a draft to add, but its review can't be opened again.
- The multiplication sign is a dot in school algebra ("4·x"), where it is usually left out: Michele's choice to make,
  for a bank or for everybody.
- The app is in English only. "Everything in French" translates the questions, not the app.
- **An AI account that has run dry** is said beside the boxes since 2026-12-29, once one call was refused. Before the first refusal nothing
  can be said: no provider tells an app what is left on a pay-as-you-go key.
- Ben Davies's pipeline: several questions at once share his one `project/` folder; his kit runs one agent at a time.

## Said by testers in November, not checked since

- The Guide said questions were in the bank when they were not.
- A fix approved at the review was not in the bank's version.
- "Carry on with the AI" answered "That draft isn't open in this bank any more".
- "Start working on it" began before the name and the category could be set.

## Projects: designed with Michele first, one at a time

1. Pipelines a person makes: copy, change, add readers, save and bring in are done (2026-12-29). Left: assistants in other places of the graph.
2. Bring your own bank: any repo, or Moodle itself (#86; a Moodle file comes in since 2026-12-28).
3. Later, not now: point at a repo that holds a pipeline and use it. Ben Davies's (T13) is the first example.
