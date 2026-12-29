# The Small steps pipeline

## 0. One form (2026-12-29): what Small steps is now

Everything from "Status" down is the first version, kept whole as the
`small_steps_v1` pipeline ("Small steps, first version" on the Assistants page).

**The idea.** The model writes only what a teacher decides, once, on one short
labelled form (`definitions/agents/form_filler/2_form.md`). Code does the rest
(`agents/question_form.py`, `agents/form_build.py`):

1. Reads the form, mending what has one reading (`2x`, `≠`, `det(A)`, a bracket
   left open, `\\\\(`), and names the rest by the form's own labels.
2. Computes it in one STACK render on hundreds of draws, and keeps the variants
   where every condition holds, every mistake differs from the answer, exactly
   one option is right.
3. Writes the variables, boxes, PRTs (follow-through included) and test cases.
4. Runs the checks of every build, then renders the text and the worked solution
   and refuses one that prints an error.
5. Sends back only the fields that are wrong, and asks for a fresh form beside
   the mend; the better one goes on.
6. A blind solver answers two variants. Where it never agrees, the form filler
   looks again, keeps or mends; a kept one is noted for the review.

**Why it won.** The first version made 20 to 79 calls a question, and most
failures were between the steps: one author not knowing what another named. One
reply has no such seams.

**Measured** (one run a plan; "passed" is STACK's checks and the blind solver):

| Pipeline, model | Plans | Passed | First time | Calls | $ each | Seconds |
|---|---|---|---|---|---|---|
| First version, Haiku 5.5 low | 10 + 7 | 11 of 17 | 9 | 20-79 | 0.043 | 182 |
| Ours, Haiku 5.5 low | 10 | 9 of 10 | 3 | | 0.017 | 75 |
| **One form, Haiku 5.5 low** | 10 | 10 of 10 | 10 | 4 | 0.004 | 25 |
| One form, gpt-oss-20b, before the mends in code | 4 | 0 of 4 | 0 | | 0.001 | |
| One form, gpt-oss-20b | the 10 | 8 of 10 | 5 | 4-12 | 0.001 | 46 |
| One form, gpt-oss-20b | the other 7 | 3 of 7 (4 and 4 before) | 1 | 4-12 | 0.002 | 90 |

The one form was mended on the first ten plans, so its 10 of 10 is on plans it had
seen. The other seven were never run on Haiku with the new pipeline: the credit
had run out. That is the first measure to make.

**Passing is not being right on so small a model.** Read by hand, of gpt-oss-20b's
last runs about 6 of the 10 and 2 of the 7 were questions a teacher could use.
The others passed STACK and the blind solver with a value the student was never
told, the answer printed in the text, a false sentence, or a solution that shows
code. Code now refuses each of these it can see (`_misread`, `looks`,
`_unshown`); a false sentence it can't. So gpt-oss-20b is a direction, not
a model to recommend yet: Haiku is.

**Tried and left out.** Three candidates at once on gpt-oss-20b: no better than two
(6 of 10 both). A solved question from STACK's library shown beside the plan
(`nearest_question`): 5 of 8, against 6 of 8 without; the model copied STACK's
own tags in place of the form's. One run each, so a hint, not a proof.

Status: **the build is built and measured** (2026-11-02, §4); **lighter agents
agreed, being built** (§6), **the plan for the next steps in §7**. The Planner, the review and the Guide are ours, unchanged;
thinking them over comes after the build (Michele: "when the author is done we test it,
then we move to the others").

Michele's request, 2026-11-02: a second pipeline, offered as a default next to ours
and next to the ones people will make, that splits the work into the smallest
sub-agents it can, to find out **how small a model each piece of work really needs**.
The current pipeline, piece by piece: `docs/pipeline/pipeline_map.md` (section C2 for
this one).

## 1. Several pipelines

From now on there are several pipelines: some ours, shipped as defaults, some made by
the people using the app (Michele, 2026-11-02). A pipeline is a piece (plan §5.2):

- `definitions/pipelines/<name>/pipeline.json`, ours (`standard`, `small_steps`); a
  person's own in `my_pipelines/` (`MY_PIPELINES_DIR`; the data folder in the desktop
  app). `definitions/pipelines/README.md` says what a file holds.
- It names its assistants (the pool in `definitions/agents/`), the arrows it adds to
  theirs, and the **block** that builds a question from a locked plan, with that
  block's settings. A pipeline wires blocks and assistants that exist; a person's own
  code never runs from one.
- The one in use is `PIPELINE` (`.env`/`settings.env`), `standard` when unset. The
  Pipeline page shows its assistants and arrows. No screen chooses it yet.
- **Ours is untouched** (Michele: "the old pipeline is not being modified, right?").
  Its agents, instructions and code are as they were; `planned_authoring` calls
  `build_question` exactly as before when the block is `author`.

## 2. Why try again what was turned down on 2026-07-31

On 2026-07-31 the same idea (one sub-agent per question part, to use cheaper models)
was turned down by argument, not measurement: shared context paid N times, a chain
that can't run in parallel, parts that stop matching (names, which variable is
compared), and a model floor set by what a program can check, not by the size of the
task. What has changed since: most of the checks a small step needs now exist (the
build's local checks, the observed qtests, the display check, the students); a local
model makes input tokens free, so a small context is about speed and reliability; and
the parts' names can be held together mechanically.

So this pipeline keeps the July rule and makes it the way to cut: **a step is as small
as its check allows**. The default stays ours; this one is the measurement.

## 3. The shape (Michele's, 2026-11-02, refined in the conversation)

Michele: "a loop between a Maxima agent and a question-text agent until the two work
together; then, those two fields taken as good, the rest, asking the Maxima agent to add
pieces where needed, for the GF too. The PRT super simple. An agent for a few basic
qtests, a loop between all this and the STACK-API, maybe an overviewer."

What was built, with the choices made (Michele: "for the choices, the recommended"):

- **Split by language, not by question part.** The **Maxima author** owns all the
  Maxima (variables, model answers, named mistakes, how each answer is graded); the
  **text author** owns everything the student reads (question text, feedback, worked
  solution). Each language has its own check (the CAS; the render and the display
  check) and each name one owner. The text author **shows variables and computes
  nothing**: every `{@…@}`, `{#…#}` and `[[if test]]` it writes holds one defined name,
  checked by code; what it lacks it asks for (`NEED name | what`).
- **The core loop.** The Maxima author writes QUESTIONVARIABLES with ANSWERS
  (`ans1 | type | ta1 | meaning`) and MISTAKES (`m1_1 | ans1 | score | meaning`); the
  text author writes the question text; the Maxima author adds what was asked. Code
  writes the note (the drawn values) and a PRT that only asks "is it the model answer?",
  and checks the two together with the build's own checks and STACK's engine on every
  variant. Then the text author reads three variants as STACK shows them (`OK` or `FIX`).
  At most 3 rounds (`core_rounds`). "Work together" is a condition code checks, not an
  agreement between two models.
- **The variants designer** (2026-11-06; the block's `variants` setting, off until measured;
  `definitions/agents/variants/`, `agents/variant_checks.py`). Measure 1 (2026-11-05) found the
  core failing on which draws make a fair exercise, the same draws whatever the model, not on
  Maxima's language; Michele asked for an agent of its own for that, and for the Maxima code
  alone to make only acceptable variants (choosing draws a last resort). Before the core, from
  the plan, it writes numbered lines: ALWAYS (a condition every variant meets) and VARIES (an
  outcome that changes, how often each value). The Maxima author builds the draws to meet them
  and writes a `CHECKS` line of Maxima for each; code runs the checks on 50 draws in one render
  and sends a line that fails back to the Maxima author with the draws it fails on. **The
  loop:** with the Maxima author, none (the code check is the contract between them); with the
  pipeline, at the one place its judgement is questioned: what the text author's reading finds
  on the drawn values goes to the designer first, which changes its lines (the Maxima author
  then redraws) or replies KEEP, accepted only when code's counts show every outcome varies
  (three variants read: two of a yes/no always agree, B42). Not with the sheet, which writes
  its conditions itself.
- **The blind solver** (recommended, on by default, can be switched off): once the core
  passes, a small model sees only the first variant as a student does and answers it;
  if its answer scores 0 against the model answer, the Maxima author keeps its answer
  (`KEEP`, noted for the review) or fixes it. The one check of the mathematics before
  the rest is built on it.
- **Then the core is fixed.** The Maxima author may only add (`ADD`, never redefining a
  name), so nothing later breaks the core.
- **The rest, in parallel:** the grading of each answer (Maxima: `CHECK: <answer test>`
  or `CHECK: flag` with `ok` in the feedback variables, the project's "AlgEquiv against
  a Maxima flag" convention; `FOLLOW` for follow-through, rule 1.2; `ALSO RIGHT` correct
  answers written otherwise, rule 1.4; `FORBID`), the feedback on each answer per slot
  (each mistake, follow-through, `wrong`), the worked solution.
- **The PRT is super simple, written by code** in one shape: node 0, is it right; then,
  with FOLLOW, is it right from the student's earlier answer (full marks); then one node
  per named mistake with its score and feedback; anything else 0 with the method hint.
- **The test cases are code's, not an agent's:** the model answers at full marks, each
  ALSO RIGHT at full marks, each named mistake on its own node; then the observed qtests
  as in ours.
- **The check loop**, at most 3 rounds (`check_rounds`): the same checks as ours. A
  failure goes back to the step that owns it when the code can tell from the engine's
  words; **the overviewer is code**, plus a **diagnostician** asked only when the code
  can't tell whose a failure is (an LLM overseer would need the whole question, which is
  the Author again).
- **What it can't build goes to the AI author:** an edit to a question already in the
  bank, and an answer box other than algebraic, numerical or matrix (the Maxima author
  replies `UNSUPPORTED`); the review is told.
- A reply that doesn't read as its format is asked once more, free, as the Author's
  format retry. No tools and no Reference picker: each agent's sheets are fixed by its job,
  and a failure brings the sheets it calls for (`DOCS_FOR`, code's map; 2026-11-04, B6).
- With the `docs_reader` tool in the pipeline's tools (2026-11-04, on by default since that afternoon;
  `agents/docs_reader.py`'s `ReferenceDesk`, the same in ours): no sheet fixed by the job. The desk
  is asked a few times a build (Michele, 2026-11-04: "la ricerca all'inizio e poi una per ciclo, più le
  ask"): once at the start for the whole question, every step getting those quoted lines; once a failed
  round, for all that round's problems, every fix that round reading the same lines; and when the Maxima
  or text author replies `ASK: <question>` (twice per step at most). The finder may name up to five
  pages and examples a lookup, and gets one more try only for an ASK.
- With the `examples_reader` tool, the solved examples are one more shelf of the same documentation, in
  the same index as the cheat-sheets: one finder call names pages and examples together, and the step
  gets the documentation's quotes and the examples' under their own headings. Small steps' index holds
  only the examples it could learn from: every block among those it writes, and one answer box at
  least that it builds (24 of STACK's 92; no JSXGraph or Parsons).

| Agent | Does | Checked by | Default (a start for the ladder) |
|---|---|---|---|
| Variants designer (with `variants` on) | which draws make a fair exercise: ALWAYS and VARIES lines | the Maxima author's CHECKS, run by code on 50 draws | Sonnet 5.5, low |
| Maxima author | core, additions, grading per answer | the CAS on every variant; the model answer, ALSO RIGHT and each mistake landing where they should | Sonnet 5.5, low |
| Text author | question text, its reading of three variants, feedback per answer, worked solution | the one-name rule; the input tags; render, leftover CASText and the display check on every variant | Haiku 5.5, low |
| Blind solver | answers variant 1 as a student | its answer graded against the model answer | Haiku 5.5, low |
| Diagnostician | names the step a failure belongs to | its reply names a real step | Sonnet 5.5, medium |

Files: `agents/small_steps.py` (the loops), `agents/small_steps_format.py` (the formats
and what code writes), `agents/build_blocks.py` (which block builds),
`agents/pipelines.py` (the pipelines), `agents/variant_checks.py` (the designer's lines on 50 draws),
`definitions/agents/{variants,maxima,writer,solver,diagnostician}/`.

## 4. Measuring "how small"

- **End to end against ours, on the same plans:** `tools/author_bench.py --pipeline
  small_steps` on the ten Author-bench cases. Right first time, passed, rounds, time,
  cost per agent (`results.json`'s `cost_by_agent`, `calls_by_agent`).
- **The ladder:** `--models a,b,c` puts every step agent on each model in turn;
  `--step-models writer=qwen3.8-27b` moves one agent and keeps the others recommended,
  to find that step's floor. The models in the list today: Sonnet 5.5, Haiku 5.5, and
  through OpenRouter Qwen3.8 27B, Qwen3.5 27B, gpt-oss-120b, DeepSeek V4.1 Flash, GLM-5.3, GLM-5.3 Flash; the
  self-hosted Qwen3 30B-A3B; on this computer (LM Studio) Gemma 4 12B and Gemma 4 E2B,
  not measured yet. Smaller ones are added to `agents/model_registry.py`.
- **A step's floor:** the smallest model passing, say, 9 of 10 cases (the threshold to
  set once the first numbers are in).
- **The bank cases** (2026-11-02, §7 step 0): `tools/bench_cases.py` writes
  `tools/author_bench/bank_cases.json` from every question's first finalized plan in the
  native banks: 92 questions, 40 *simple* (one or two algebraic, numerical or matrix
  boxes, no JSXGraph, Parsons, GeoGebra or units), 10 with a choice box, 42 others.
  `--cases-file … --set simple --runs 2` runs them, each case more than once, and the
  report says how often each passed.
- Still to build: a bench per step with golden inputs derived from the merged
  questions, so a step's failure is its own and not an earlier step's.

### GLM-5.3 Flash loops (2026-11-03, PROJECT_LOG.md of that day, afternoon to night)

The held-out cases (B67, B68, B70-B76, B80, 10 x 2) were never used for mending; each
measure ran after a batch of changes.

| Measure | Passed | Right first time | Cost | After |
|---|---|---|---|---|
| H0 | 60% | | | the afternoon's five loops |
| H1 | 75% | | | loops 6-10 |
| H2 | 50% | | | loops 11-14 and the five structural changes; the flag wrapper bug (shown to the model, copied) |
| H3 | 80% | 2 | $0.78 | the wrapper moved to the PRT, `&&`, settings names |
| H4 | 95% | 5 | $0.65 | matrix inputs tested one seed per call, draw loops as rows, `ok` freed, the numcheck block by code, NEED expressions named |

On the same six held-out cases, one build each: Small steps all on Sonnet 6/6, 3 right
first time, $1.19; ours on Sonnet with the code tools 6/6, 5 right first time, $0.39.
Haiku on all Small steps agents (B2-B14, 5 x 2): 8/10, 8/10, then 9/10 after the night's
changes, 1.4 cents a build.

The varied set (B6, B10, B42, B58, B61, B77, B78, B81, B85, B89: four banks, more parts, never
mended on) and the hard draws (B9, B13, B14, B18, B24, B40, B41, B51, B54, B69), late that night:
varied 8/20 and 10/20 without the sheet, 7/20 and 9/20 with it; hard draws 11/20 without, 12/20 with.
Held out H5: 18/20, 8 right first time. The varied set is the yardstick for the pipeline review.

### The bank cases, measured (2026-11-02, Haiku as the Maxima and text author)

| Run | What it added | Simple (40 x 2) | Right first time | Cost |
|---|---|---|---|---|
| baseline | rows, tidy Maxima | 53/80 (66%) | 14 | $0.97 |
| levers | candidates, solved examples, tidy text | 65/80 (81%) | 33 | $1.32 |
| round 3 | values to the Maxima author, collision probe, signs | 64/80 | 29 | $1.58 |
| round 4 | forms, decimals, choice boxes | 65/80 | 21 | $1.54 |
| round 5 | sig figs, `+c`, `ans2`, the exclusion recipe | 42/49 completed (86%; round 4 on those 49: 38) | 18 | $0.82 |

Round 5 was cut by the Anthropic credit running out (31 builds crashed). Choice set
(10 x 2): 0/20 with a bug of mine (the core's default test typed the options list), then
10/20 after the fix, 4 of its builds cut by the credit. Mean time a build: about 100 s.

**Every agent on Grok 4.20 (no reasoning), same code as round 5** (2026-11-02, late night):

| Set | Grok 4.20 | Haiku on the same cases | Grok cost a build | Haiku |
|---|---|---|---|---|
| Simple, the set's first 10 (B2-B19) x 2 | 7/20 (35%) | 15/20 (round 4) | 6 ¢ | 1.9 ¢ |
| Choice, 10 x 2 | 3/20 (15%) | 10/20 | 10 ¢ | about 2 ¢ |

Weaker and about four times dearer. Its failures are mostly ones code already names, but it
doesn't mend them in three tries: a change note written as a line of the code (7 of
the 30 failed builds), a choice box's options written in ANSWERS instead of a variable
(7), `concat` again after being told STACK forbids it (3), a variable named `simp`,
mistakes equal to the answer on some draws.

**Every agent on GLM-5.3 Flash, five loops of measure and mend** (2026-11-03; an open model, MIT, 320B
total and 18B active, about 160 GB at 4 bits: a small server's model). Each loop: the 10 simple cases
once, every built question read again by hand for quality, the causes mended in code, the next loop on
the new code. Loop 5 on the 10 choice cases, which no loop had seen. No agent's instructions changed.

| Loop | Passed | With nothing left for review | Right first time | Billed by OpenRouter |
|---|---|---|---|---|
| 1, simple | 6/10 | 5 | 3 | $0.14 |
| 2, simple | 6/10 | 6 | 4 | $0.10 |
| 3, simple | 6/10 | 6 | 2 | $0.12 |
| 4, simple | 8/10 | 8 | 2 | $0.11 |
| 5, choice (held out) | 3/10 | 3 | 0 | $0.27 |

Haiku on the same cases: simple 15/20, choice 10/20, about 2 ¢ a build; GLM-5.3 Flash: 1 to 3 ¢.
One run a case, so a loop's number moves by about 2 with luck alone. What the loops mended is in the
log of 2026-11-03. Choice questions are where it is weakest: options with no right one, mistakes
that coincide with an option or with each other, the ADD step's format.

Every billed run waits for Michele's go, as usual.

### First measure (2026-11-02, recommended models, `experiments/author_bench/20261102_111202_small_steps-first`)

Small steps built 6 of the 10 cases; the other 4 (A2 Parsons, A3 units, A6 and A9 a
choice) went to the AI author, as designed. On those 6, against ours on 2026-10-22:

| Same 6 cases | Small steps | Ours |
|---|---|---|
| Passed | 3 (A1, A4, A8) | 4 (A1, A4, A8, A10) |
| Right first time | 1 | 4 |
| Cost | $0.39 | $0.61 |
| Time | ~520 s | ~300 s |

A5 and A7 failed in both. A10 (a JSXGraph point) should have gone to the AI author;
the Maxima author built a typed box instead. About 90% of Small steps' cost was the
Maxima author (Sonnet). Of its 12 failures, 5 were format, not mathematics: prose, `≠`,
backticks or a missing `;` in QUESTIONVARIABLES, a sentence in TESTOPTIONS. Each cost a
whole round, and A7 ran out of core rounds on them alone. The other 7: grading that
failed its tests (A4, A5), an invented function (A5), a mistake equal to the model
answer on some draw (A10).

### The Maxima author on Haiku (2026-11-02, `…_small_steps-haiku-maxima`, the same 6 cases)

Haiku sent A5 and A10 to the AI author (A10 rightly: a JSXGraph point). Of the 4 it
built, 3 passed (A1, A4, A8), as with Sonnet; A7 failed on a CAS timeout three rounds
running (the question variables computing too much to exclude draws). On those 4:
$0.06 instead of $0.21, but slower (A1 249 s against 84 s). $0.36 in all, $0.28 of it
the AI author on A5 and A10. Haiku's failures differ from Sonnet's: a loose CHECK line
(`PartFrac, x`, 3 of 4 cases, each a whole round), FacForm without its variable, the
text author writing `x-{@a@}` for a negative `a`, a NEED holding an expression instead
of a name.

### Haiku again, with `tidy_maxima` on (`…_small_steps-haiku-tidy`, A1, A4, A7, A8, $0.06)

3 of 4 passed (A4, A7, A8; A7 for the first time, by another way of excluding draws,
which one case doesn't credit to the tool). A1 stuck on its partial-fraction grading.
No round was lost to the CHECK line: the tool read it in every case, and 12 replies
went back free instead of costing rounds. It showed three slips of its own, mended the
same day: `CHECK: PartFrac, TESTOPTIONS: x` kept the label in the options (STACK
evaluated it to `x`, so it worked by accident); `FOLLOW: (none)` was read as a flag's
name (3 free retries); `NEED: a, b | …` wasn't read as two names.

**Ours hardly makes form errors:** of the 165 failed checks in `api_check_log.csv`
(2026-07-04 to 2026-11-01), 1 was a parse error. What would help ours is further down
the list in §6 (the grading menu, draws computed by code, templates).

### STACK's own review list, and where each item lives (2026-11-03 night)

STACK's guidance for AI authors (upstream issue 1925, branch `iss1925`, commit 6dae2a2,
`agents/stack_question_review.md`; our issue #49) has an optional question-review list.

| Item | Where it lives here |
|---|---|
| Variants: structural cases, shortcuts, collisions of answers and mistakes; every case of a small family | the sheet's check of every draw (code); shortcuts: the reader |
| Negative and diagnostic tests reach their branch on every deployed variant | the test cases code writes, on 10 variants |
| Independent results, valid alternatives, plausible mistakes | the blind student, ALSO RIGHT, the collision probe |
| Every reachable feedback branch, read as the student sees it | the display check reads each branch the tests reach (`branch_feedback`); reading it for sense: the final reviewer, not built |
| Feedback from a property; what it establishes, what is left, a next check | the text author's feedback lines (drafts) |
| The solution explains decisive choices and every conclusion | the text author's solution lines (draft) |
| Who checked what; never passing tests as a person's approval | the "Checked by" line of every passed build |
| Objective, prerequisites, domain; what the answer format is evidence of; accepted answers and form; source and licence; the marking policy | **the Planner**: kept for its small steps |
| Blank, partial and malformed answers on the real site; layout, keyboard, colour | not here: no Moodle connection |

## 5. Not yet

The order for all of it: §7.

- The Planner in small steps: **built, not measured** (2026-11-05, branch `small-planner`; `docs/small_steps_planner.md`). The review and the Guide: not yet.
- **Showing this pipeline in the interface** (Michele, 2026-11-02: "at some point I
  want this pipeline visible in the user interface too"), with its steps and templates
  as pieces a person can open.
- Choosing the pipeline on a screen; a person making their own on a screen.
- Notes from the person during a build reach the AI author, not these agents.
- Edits to a bank question, units, Parsons, JSXGraph, PRTs grading several inputs
  together: the AI author's (choice boxes are Small steps' own since 2026-11-02).

## 6. Lighter agents (agreed 2026-11-02, being built)

Michele, after the first measure: "the goal is to use the smallest models possible, but
we can use them several times. They can loop between themselves, we want many parts
deterministic, but in the end the system must be able to produce questions. Maybe not
long questions with complicated PRTs, as the other pipeline does, but simple questions
should be very doable." And: "I want to have to intervene little."

**The rule: every model call makes one small decision, and code checks it right after.**
A retry then carries a precise error about one line ("line 3, variant 2: m1_1 equals
ta1"), not "the question doesn't pass", so iterations can be many and cheap: Haiku is
1/20 of Sonnet's price (`agents/pricing.py`), and a local model is free. What code can
write, code writes; what code can check, code checks before STACK. STACK's check on the
whole question stays, as the safety net.

**The Maxima author's job, cut into a chain** (each step: its own check, its own few
tries; independent steps in parallel):

1. *The answer boxes* (code): from the plan, the kind of each answer → a template, or
   the AI author. A model only when the plan is ambiguous.
2. *The parameters* (model): `a | integer -6..6, not 0, 1`, in a small vocabulary.
3. *Values and model answers* (model): one line each, `name | expression | meaning`;
   code writes `name: expression;`. Checked per line: one expression, defined names
   only, computes on every draw, has its box's shape (a number, a matrix…).
4. *Named mistakes* (model, one call per answer): one line each; code drops the draws
   where a mistake equals its model answer.
5. *Exclusions* (model writes the conditions as true/false lines; code enumerates the
   draws, filters them with the CAS and writes `rand([...])` over the good ones,
   balanced by outcome when the plan asks; a sample when the space is large). An
   exclusion is guaranteed, not hoped for (A1's plan lost one "without a loop").
6. *Grading* (model picks from a menu, code writes the test, options, flags, node and
   test cases): exact value, number within a tolerance, **rounded to N significant
   figures or decimals with partial credit for another rounding** (A3, A7),
   factored/vertex form, up to a scalar multiple, **follow-through from an earlier
   answer** (the model writes only how this answer depends on the earlier one). The menu
   is a file, a piece people can extend; outside it, the AI author.
7. *Choice options* (model, one line each: `value | text | right? | feedback`): code
   writes the list, the shuffle, the input, the PRT and one test per option. Checked:
   one right option (radio, dropdown), at least one (checkbox). Choice boxes are 158
   of the 435 inputs in Michele's five banks (2026-11-02 count; algebraic 146).

**Review by independent computation, not by rereading.** A small model rereading its
own work finds little. Two calls doing the same thing blind, compared by code, does: the
blind solver already checks the model answer this way; it extends to named mistakes
(the solver is told "the student forgets the minus sign" and writes what they would
type; code compares with the Maxima author's line). Where the answer is a pick from a
few options (a menu entry, which option is right), three calls and the majority.

**The price is time** (more calls in a row): independent steps run in parallel, and
small models answer fast. The bench measures it.

**Levels, not only pieces** (Michele, 2026-11-02: besides splitting by field, "within
a context, several loops going ever more specific: writing the plan already makes the
author's work much easier, and at each later step the plan could become something more
detailed, closer to the fields' real format, ever closer to pseudocode, then to XML").
Two axes: across, by field and language (the Maxima author, the text author); down, by
level. A level is worth having when code can read and check it: a level in prose passes
its errors on unseen, and every hand-over can lose a piece of the plan. So "ever closer
to pseudocode" means **ever more structured**, and the last step, to XML, is code's
alone:

1. *The plan*: prose, the Planner with the person (as today).
2. *The skeleton*: the parts, each answer box and its kind, the mistakes the plan names,
   and whether a template or the AI author builds it. Code reads what the plan states; a
   small model only where it's ambiguous. Checked: everything the plan names has its place.
3. *The question spec, filled*: parameters, values, model answers, mistakes, the grading
   entry; then the text and the feedback in their slots. The small steps above live
   here, each checked.
4. *The XML*: code only (what `fields`, `prt_block` and `qtest_blocks` do today).

Every level gets the plan itself as well as the level above, and code checks that the
plan's items are covered (each named mistake has its row, each part its box). Loops of
draft → another model's reading → revision belong where code checks little: the text,
the feedback, the worked solution (the text author's reading of three variants is one).
The spec is also what the interface should show and let a person edit (§5): readable,
independent of the model. Written one day by the Planner itself, it would make the
author's work almost a transcription.

**Code tools belong to no pipeline** (Michele, 2026-11-02: "the tools we build aren't
for this pipeline specifically: they are tools, and we decide which pipelines call
them"; and they "make the other road, the one we've used so far with Sonnet and Opus,
better" too). Each is in `agents/code_tools.py` with what it does and the blocks that
call it; a pipeline turns it on in its file (`"tools": [...]`). Ours turns on
`tidy_maxima`, `tidy_castext`, and the docente, `docs_reader` with `examples_reader`
(Michele, 2026-11-05, after the varied set × 2: 20/20 with it, 17/20 without).

**Built so far:**
- `tidy_maxima` (`agents/maxima_tidy.py`), on in Small steps: mends what has one
  reading in QUESTIONVARIABLES, ADD, FEEDBACKVARIABLES and a test's options (`≠`, `π`,
  dashes, backticks, a missing `;`, comments outside ASCII), names the statement and
  line of prose, an open bracket or LaTeX outside a string, reads a loose CHECK line
  (`PartFrac, x`, `algequiv.`) and asks again for options a test can't do without
  (`agents/answer_tests.py`). What it mended goes to the review.
- `format_retries` (a block setting, 2 in Small steps): a reply that doesn't read goes
  back that many times, free.
- The Maxima author's variables as rows, `name | Maxima expression | what it is`
  (QUESTIONVARIABLES and ADD; Michele: "whatever you choose, as long as it's truly
  minimal"): code writes `name: expression;`, one line per line, so an explanation has a
  column of its own and a problem's line is the author's; a Maxima statement still
  reads. The text author sees each variable with what it is, as a comment.
- Generate and verify for the core (`core_candidates`, a block setting, 3 in Small
  steps): that many cores asked at once; each is checked alone by the build's local
  checks and the engine (with the text so far, or a placeholder holding only the answer
  boxes' tags); the first accepted is kept, else the first that read goes on. UNSUPPORTED
  holds when most candidates say it. Known: what code tidied in a discarded candidate
  still reaches the review's notes.
- `golden_examples` (`agents/golden_steps.py`, a code tool, on in Small steps): each step
  reads two solved examples of that very step from the finished questions whose plan is
  most like this one (plain TF-IDF over the plans), never the question being built: the
  core (plan and core), a grading of an answer box of the same kind, a simple question's
  text. `tools/build_golden_steps.py` builds them from the banks into
  `reference/examples/golden_steps.json`, which stays out of git (bank content, not
  code; in the app, examples come from the person's own banks, and a colleague's will join).
  From the five banks: 83 questions, 52 cores, 132 gradings, 61 texts. Flags are renamed
  `ok` as Small steps names them; a text that fails the text step's own checks isn't kept.
- `tidy_castext` (`agents/castext_tidy.py`, a code tool, on in Small steps): an answer
  box's missing `[[validation:ansN]]` or `[[feedback:prt_ansN]]` placed by code after its
  other tags; a `{@a@}` after a sign, when the variables say `a` can be negative (ranges
  followed through sums, products, powers, roundings), sent back free with the fix, in
  the question text, the feedback and the worked solution. On the 74 bench drafts it found
  5, all real, all in worked solutions. Also: a sign before a fraction whose numerator is
  such a variable (`+ \frac{{@a@}}{x}`), and `<`, `>`, `<=`, `>=` inside maths written
  `\lt`, `\gt`, `\le`, `\ge` (a browser takes a bare `<` for an HTML tag and drops the rest).
- The reading of the variants says whose each fix is: `values:` goes to the Maxima author,
  `text:` to the text author (on the bench, degenerate draws sent to the text author, who
  can't change them, cost whole builds).
- Named mistakes checked against their model answer and each other on every variant,
  with STACK's own `ATAlgEquiv` evaluated in the question, once the engine accepts the
  core and in every candidate: a collision goes back to the Maxima author with the
  variants, before any grading exists.
- **Choice boxes** (radio, dropdown, checkbox; §7 step 4): the Maxima author writes the
  options as the model answer (`[[value, true|false, "display"], ...]`) and a named
  mistake as a wrong option's value; code writes the rest: the input without its
  validation line, the PRT comparing with `first(mcq_correct(ta1))` (a checkbox as sets),
  the test cases with the right option's value. No model writes their grading, and the
  blind solver doesn't grade them (it would type the option's text, not its value).
- The named mistakes are checked on 5 variants, not all ten: each variant, for every
  candidate, is a render; a rarer collision is still caught by the test cases.
- Mended or asked free by code, from what the bench's failures showed (2026-11-02):
  a mistake equal to the answer on *every* variant is the answer in another form, so the
  grading is told to test the form and AlgEquiv is refused; an input refusing a decimal
  model answer takes decimals (`FORBIDFLOAT: 0`); a model answer ending in `+c` is graded
  by `Int`; question variables reading a student's answer (`ans2`) go back; under
  `NumSigFigs`/`NumDecPlaces` the test cases type the model answer with `dispsf`/`dispdp`;
  every fix about the drawn values carries the way to exclude draws (draw from the list
  of good ones); `name: expression | meaning` and a meaning holding `|` read.

**Built 2026-11-05 (PROJECT_LOG.md, that evening and night; nothing measured yet).** Aimed at
the Maxima author's failures on the bench (733 in 571 builds: grading 29%, runtime errors
23%, degenerate draws 20%, a mistake equal to the answer 11%):
- `maxima_eval` (`agents/maxima_eval.py`, on): the Maxima author may write `EVAL: <Maxima>`
  lines; code runs them on the local engine on three variants and sends back the values or
  the error, like ASK lines. Its offer line is a draft for Michele.
- `choose_seeds` (`agents/seed_choice.py`, on): code tries up to 40 draws and deploys the
  first ten where every test case passes and every question note differs; the stored
  question keeps exactly those, and the dropped ones, with their reasons, go to the review.
  Fewer than five good draws: exact counts per test case go to the Maxima author. The right
  answer marked wrong on more than a quarter of the draws, or a test failing on every draw,
  is the grading's to fix, never a reason to drop draws. Ours: Michele's call, since it
  changes what a bank stores.
- `mistake_check` (`agents/mistake_check.py`, on; one small call per variant): the solver,
  shown only each named mistake's description, says what that student would type on two
  variants; the engine compares with the core's value (algebraically; within 1% only for
  decimals); a disagreement goes back like the solver's (KEEP or fix).
- `nearest_question` (`agents/nearest_question.py`, off until measured): the library
  question closest to the plan's goal, above a measured threshold (0.26), given whole in
  the steps' format to the Maxima author's first core message, to adapt.
- The examples shelf is STACK's library (2,479 questions; Doc-Examples left out), searched
  by code: at most 15 by the plan's goal and the Maxima so far, plus STACK's feature
  examples and templates always; quotes widened to whole units; variables as rows.
- The bench: `tools/failure_kinds.py` counts failures by kind per run; `--user-rounds N`
  rebuilds a failed case with a simulated teacher's answer (prompt draft in
  `tools/author_bench/simulated_user.md`), reporting pass after each round.

**The order** is §7. Each step's instructions shrink to a few lines (Michele: "truly
minimal").

## 7. The plan (2026-11-02, revised the same evening)

**Why small** (Michele): to reach **self-hosting the app** as soon as possible, so the
agents cost as little as possible. "Today I don't think self-hosting is possible, but
the smaller the single agents, the sooner we get there." And not the author alone: "in
this pipeline everything will have to be made smaller".

**Why the first plan was revised** (Michele: "do you think we could do better?").
Steered by 10 cases run once each, a change can't be judged (A7 passed or failed by
chance); code removes the surface slips but not the hard core (turning the plan into
the right formulas, mistakes and grading), where small models give way; the text side
had little; and there was no finish line. So: measure first, then the two levers small
models answer to best (examples, and generate-and-verify), then determinism where the
measure says.

**The finish line** (a proposal, to set with Michele): on the bench of simple
questions, 80% pass with no person, every step on Haiku or smaller, under 5 cents and
3 minutes a question; then the same with a self-hosted model.

Each step: built with its tests and the free bench; then a billed run on Michele's go,
its numbers in §4, an entry in the log.

| # | Step | Why |
|---|---|---|
| 0 | **The instrument.** From the 135 finalized plans in the banks (111 in the Test bank) and the questions they became: a bench of 50 to 100 *simple* questions (chosen by code: at most two answer boxes of kinds Small steps builds), three runs each (about $5 a full run on Haiku, from this day's costs); and golden inputs and outputs **per step**, derived from the finished questions, so one step is measured alone, for cents. **A colleague's golden examples** join both when they come | today's bench can't tell a better step from luck |
| 1 | **Examples per step**: two or three solved examples of that very step, from the most similar golden questions (retrieval; the 2026-07-30 design already put examples in a RAG) | a small model imitates far better than it follows rules |
| 2 | **Generate and verify**: where code or the CAS can judge (the model answer against the blind solver, mistakes against the answer, test cases, the grading entry), N candidates in parallel, the first that passes kept. Free on a self-hosted model | a model right half the time, five tries and a verifier: right far more often (less than the 97% independent errors would give) |
| 3 | **Determinism, in the order the measure shows**: the small mends seen in the runs (the missing `[[feedback:…]]` tag placed by code, `x-{@a@}` with a negative `a` caught before render, a NEED holding an expression defined by code); the skeleton and spec made explicit (§6's levels, the way to the AI author decided there); the grading menu (rounding with partial credit, forms, follow-through); choice boxes (158 of the 435 inputs in the banks); draws computed by code; named mistakes computed twice | the slips of §4, ranked by how often each step fails on step 0's bench |
| 4 | **The ladder to self-hosting**: each step's floor, down to the self-hosted models in `agents/model_registry.py` | how small each step can go |
| 5 | **Beyond the author**: the same method (a bench per agent, examples, verification, determinism) for the Concierge, the Planner, the review, the Guide and the students. The Planner can't stay the strong reasoner in a small world: there the person's judgment carries the plan, and a Planner in small steps asks them clear choices and writes the skeleton | "everything will have to be made smaller" |
| 6 | **Templates**: Parsons, JSXGraph (a point to drag), units | what goes to the AI author today |
| 7 | **In the interface**: the pipeline, its code tools and the spec on the Pipeline page (`pages.json`, `next/*.json`, the browser test; CLAUDE.md) | visible and editable |
| 8 | **For ours**: which tools to turn on in ours (the `author` block has to call them first), with a bench before and after | the tools make ours better too |

The branch goes into master by a pull request when Michele says so (it changes nothing
of ours unless a pipeline file turns it on); a pull request runs the whole suite.
