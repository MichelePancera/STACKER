# Small steps' Planner

Status (2026-11-05): **built, and measured on GLM-5.3 Flash** (§ Measured below, and PROJECT_LOG.md's
"2026-11-05 (evening)" entry). Branch
`small-planner` (from `small-steps`), worktree `C:\Users\ACER\stack-agents-small-planner`. The app's chat
still plans with ours: the Small steps pipeline file names the new plan block, and the planner bench
runs it. Wiring it into the app's planning session is a later step.

## Why

Michele, 2026-11-05: what Small steps must minimise is **the largest model anywhere in the pipeline**.
A new user already sets up a Forgejo or GitHub account and learns STACK and STACKER; asking them for an
API key and an ongoing spend as well scares them off. The author's small steps run on GLM-5.3 Flash, but
the plans the author bench builds from were written by the Planner on Sonnet. So "GLM passes 90%" means
"GLM plus a Sonnet plan", and the Planner was the largest model left. The reference model for the tests
is GLM-5.3 Flash, the same as the author's loops ("deve essere lo stesso"); whether it is too small is
for Michele to discuss once there are numbers.

The July rule still holds: roles are splittable, questions are not (2026-07-31). The Planner is split
by job (understand a message, propose a field, ask one question), never by part of the question, and
code holds the whole plan.

## The shape

| Who | Does | Checked by |
|---|---|---|
| Code | keeps the plan as a form; knows who decided each field; picks the ONE next question; searches similar questions; writes today's plan from the form | itself |
| Plan router | what kind of message: plan, yes, go ahead, pick N, stop, app, other | the reply is one of them |
| Plan listener | the teacher's message as the rows it changes | the rows read; a changed field passes the form's checks, or goes back (then the teacher's words are kept and asked about) |
| Plan drafter | the fields nobody decided, a group at a time: what it tests and its parts; the values drawn; each part's box, right answer, what counts as right; the mistakes | the rows read, only its group's keys, the group's checks |
| Plan voice | the message: one question, in the teacher's language and words | one or two sentences; code's own words if not |
| Plan reader | once, offline: the words of a library question's plan (what it tests, what each part asks, each mistake's hint) | the rows read; only the words' keys; no 8-word run copied from the question |

Agents: `definitions/agents/plan_{router,listener,drafter,voice,reader}/`. Code:
`agents/plan_form.py` (the form), `agents/plan_reader.py` (a finished question read into a form, and two
forms compared), `agents/plan_library.py` and `tools/build_plan_library.py` (the plan library),
`agents/plan_search.py` (the search), `agents/plan_check.py` (the drafter's Maxima: draws read into Maxima, names
never drawn, words in an expression, the engine on three draws), `agents/small_planner.py` (the conversation),
`tools/planner_bench.py` (the bench). The pipeline file's `"plan": {"block": "small_planner", ...}`
(`agents/pipelines.py`'s `PLAN_BLOCKS`; ours is `planner`, the default).

## The form

One row per line, `KEY | value`, so a small model writes a few rows and code checks each one:

    GOAL | Differentiate a product with the product rule
    PARAMETER a | integer -6..6, not 0
    PART 1 ASK | the derivative of x^2*e^(a*x)
    PART 1 BOX | algebraic
    PART 1 ACCEPT | any equivalent form
    PART 1 MISTAKE | 2*x*a*e^(a*x) | 0 | the derivative of a product is not the product of the derivatives

A part with several answer boxes (a point's coordinates; x, y and z of a system: B81) names each box,
and each box has its own kind, right answer, what counts as right and mistakes (2026-11-06):

    PART 2 ASK | the solution at k = k1
    PART 2 BOX x | algebraic
    PART 2 ANSWER x | sol[1]
    PART 2 BOX y | algebraic

A part's only box has no name, so the rows of a one-box part are as they were. The first named row names a
part's only box; a row without a name on a part with several is sent back; `PART 2 BOX y | (remove)` (or
`(none)`) removes a box. A finished question is read the same way (`agents/plan_reader.py`'s `part_groups`):
where its text labels its parts ("Part 2.", "(b)", "a)", "Passo 3."), a part holds every box up to the next
label; without labels, one part per box, unless one PRT grades a box with the one before it. On today's banks
22 questions of 154 have such a part, in STACK's library 13 of 1,320.

The fields: today's plan sections cut up, plus STACK's own review items that belong to the plan (upstream
issue 1925, kept for this on 2026-11-03): what the student does (ASKS, from the Planner's own list), what
the course has taught (COURSE), what counts as right (ACCEPT, **a menu**: any equivalent form, factored,
N significant figures, within T, up to a constant, has the property..., other: in words), the marking,
the solution, the source and its licence. KEYWORDS (English search words) is code's and the search's.

Every field records who set it: the person, an assistant, an example (the id of the plan it came from),
or code. **The person's field is never changed by anyone else.** The plan shown to the person marks with
`*` what was proposed; the goal and the parts wait for the person's confirmation before anything is built.

From the form, code writes today's plan (`GOAL (non-negotiable): ...` to `ADDITIONAL LANGUAGES`), so ours
and Small steps build from it unchanged.

## The conversation

1. The request: the drafter writes what it tests and the parts; code searches the plan library with its
   KEYWORDS; the drafter writes the values, the parts and the mistakes with the two nearest plans as ideas;
   code fills what the house rules decide (penalty 0, follow-through full marks, solution shown). The first
   reply is a full draft, the similar questions, and one question: what it tests and its parts, together.
2. Each message: the router says what it is. A yes confirms what was asked. A change goes through the
   listener; a changed goal or a changed part redrafts the values, the parts and the mistakes where
   nobody decided (the levels of `docs/small_steps_pipeline.md` §6). A pick starts from that question's
   plan, its source and licence written into SOURCE by code. Go ahead takes the goal and parts as
   proposed. Stop stops.
3. Once the goal and the parts are agreed, the search runs again **with the form** (Michele: "when the
   plan starts to become clear"): words, the Maxima of its answers and mistakes, and its shape (number
   of parts, boxes, kind of right answer). New proposals are shown.
4. Code asks next about what is still wrong (`plan_form.problems()`: a box off the list, an ACCEPT off
   the menu, a task that names a form graded as any equivalent answer, decimals with an exact answer, a mistake without a hint, a choice that varies with no CASES, a value named like a Maxima
   setting, follow-through from a later part...). A yes to such a question waives it, and so does an answer
   the rows don't take, when the build can do without it (the cases, how close, the form, a hint): the
   cases keep the teacher's words (2026-11-06: B81's cases were asked three times, B61's "exact" twice).
5. Then the whole plan, asking for approval; a yes makes it ready for Build it. A change after that makes
   it not ready again.

The review of the built question stays ours for now. `SmallPlanner.check_built(xml)` is its check by
code: where the built question differs from the plan's form (7_review.md's point 1).

## The plan library

Since 2026-11-26 the library has two sources, joined by `agents/plan_library.py`'s `load_library()`: STACK's
library comes with the **open bank** (`index/plan_library.json` in its clone, `OPEN_BANK_DIR`; written by
`tools/build_open_bank.py`), and the person's own banks are indexed on their machine, free, rebuilt when a
bank's commit moved (`reference/plans/private_index.json`, gitignored; `python tools/build_plan_library.py`).
Before, one local build held both, and where it wasn't built the Planner found nothing, silently:

- **STACK's library without HELM**: 1,248 questions, CC BY-SA 4.0. HELM's 1,231 are CC BY-NC (Michele,
  2026-11-05: the app may one day be paid for; issues #52, #53).
- **Our banks**: 154 questions, 79 with the plan their teacher agreed.

Code reads every question into its form. From STACK's library it copies no text (Michele chose search
and inspiration, #52); from our banks it keeps each part's words and the mistakes' feedback. The words
(GOAL, ASKS, COURSE, CASES, KEYWORDS, each part's ASK, each mistake's hint) are the plan reader's, one
call per question: `--words 20` on a sample, `--words all`. Written on 2026-11-05 on Haiku 5.5 (1,282 of 1,402, $0.74). What code reads, on the
1,248: 1,845 parts; what counts as right read for all but 12 (notes boxes, ungraded ones).

## The bench

`tools/planner_bench.py`: a bank question is what a simulated teacher wants (`tools/planner_bench/teacher.md`;
Haiku 5.5, fixed, so it doesn't move with the Planner's model). The teacher writes a short request,
then answers until the plan is ready, it stops, or 8 messages. Arms: `small` (every small step on
GLM-5.3 Flash by default), `ours` (today's Planner, any model), `bank` (the agreed plan: the ceiling).
Measured: ready or not, the teacher's messages, fidelity (agents/plan_reader.py: per part its boxes, what
counts as right in each, follow-through; the number of parts; values drawn or not; 0 to 1) of the plan's form and,
with `--build`, of the question Small steps built from it; the differences in words; cost by agent; time.
The case's own question is never proposed to it.

Dry runs, all three arms, B2 and B21, with `--build` on the local engine: every wire works, $0. The
numbers of a dry run mean nothing (scripted steps).

## Measured (2026-11-05 evening, GLM-5.3 Flash; the teacher on Haiku 5.5)

One run a case. Set A: the ten held-out simple cases; set B: the varied set. Ready = the plan reached Build it
within 8 of the teacher's messages; fidelity as above.

| Round | A with-own | A neighbours | A off | B neighbours | B with-own |
|---|---|---|---|---|---|
| 1 (before the mends) | 7/10 | 10/10 | 5/10 | 5/10 | 6/10 |
| 2 | 9/10, 0.85 | 9/10, 0.89 | 8/10, 0.88 | 8/10, 0.77 | 5/10, 0.77 |
| 3 (own always there; the teacher may pick it) | 10/10, 0.955 | | | | 9/10, 0.84 |
| 6 (several boxes a part; 2026-11-06; round 5 scored again with the new reader: B 8/10, 0.74 and 7/10, 0.81) | | | | 6/10, 0.73 | 8/10, 0.81 |

Read by hand (round 2, library on): simple set 6 good, 3 fair, 1 poor; varied set 3 good, 5 fair, 2 poor. Neighbours
alone don't show a gain in structure (they shorten the talk: 4.1 teacher messages against 5.5 off on set A); the
question itself in the library does: set A 0.955 against 0.885, the original's mistakes 15 of 26 against 9. About 0.8 cents of GLM per conversation, plus the teacher's 0.5 cents.

What the plans still get wrong, and the code each calls for: names used but never drawn; a slip a teacher must
catch (`a#b` as a cross product, an "entrywise product" that isn't one, `rand(-3,3)`); a task that names a form
("decompose into partial fractions") graded as any equivalent form. Next: the plan's answers and mistakes on
the engine, a required-form question, an undefined-name check, the plan reader's words on the library.

What can go to ours, piece by piece and measured: `docs/small_steps_for_ours.md`.

## Not yet

- `--build`: the ready plans built by Small steps, end to end (the plans are measured, not yet built from).
- The app: the planning session choosing the plan block from the pipeline file; the form in the plan
  editor; buttons for approve and the proposals (`docs/ui_restructure.md`'s rules for a page's states).
- The review in small steps: the model's part (reading the maths and the feedback for sense, one call per
  branch), the decision by buttons.
- Remembering rules, reporting problems and reading the app's docs: ours' Planner does them; here an
  `app` message is turned back to the Guide.
- An Italian request searches the English library through the drafter's KEYWORDS; not measured.

## The agent text

A line per rule: the five `1_job.md` files, the group instructions in `agents/small_planner.py`'s `GROUPS`
and `menus()`, its fixed lines (`OFF_PLAN`, `STOPPED`, the questions in `_next`), and the bench's teacher
(`tools/planner_bench/teacher.md`). Michele, 2026-11-06: the new lines are fine as long as they stay
minimal. Checked that day: the one line not minimal any more was "a part has one answer box", which became
the line that says how several boxes are written.
