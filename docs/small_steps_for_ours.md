# What Small steps can give ours

Michele, 2026-11-05: "cerca di capire cosa e quanto di quello che stiamo costruendo può essere passato
all'altra pipeline". Ours is the standard pipeline: the Planner (Sonnet) writes a prose plan with the
person, the reference desk and the AI author (Sonnet) build it, the Planner reviews it. Small steps is the
other one (`docs/small_steps_pipeline.md`, `docs/small_steps_planner.md`). The rule for both (Michele,
2026-11-02): code tools belong to no pipeline; a pipeline turns on the ones its blocks call.

## How much, in short

- **The author's side**: of the 9 code tools, 4 are already on in ours (`tidy_maxima`, `tidy_castext`,
  `docs_reader`, `examples_reader`: ours 20/20 on the varied set with the desk, 17/20 without, 2026-11-05).
  3 more can go with some work (`maxima_eval`, `choose_seeds`, `mistake_check`). 2 can't, or not yet
  (`golden_examples` is shaped for one step at a time; `nearest_question` waits for the licences, #52).
- **The Planner's side**: of the 2,826 lines written for the small Planner, about half works for ours
  as it is:
  - the plan library, the plan reader's words, the search and the reader of a finished question (926 lines);
  - the planner bench with its simulated teacher (481 lines).

  About a third needs ours to write a structured plan, which is the small Planner's shape:
  - the form and its checks (977 lines).

  The rest is the small Planner itself (442 lines): its conversation led by code, and its four small agents.

## Measured today: the plan checks on ours' plans

The 79 plans our Planner agreed with teachers in the banks were written as the form's rows (by the plan
listener on GLM-5.3 Flash), then checked by `plan_form.problems()` and `agents/plan_check.py` on the engine.
Cost $0.09.

- 16 of 79 didn't read as rows at all. Many others lost their goal or their parts on the way. The small
  listener isn't a transcriber of whole prose plans.
- What the checks found is style, not defects:
  - 20 draws written in words, and 19 expressions with words in them. For a Sonnet author, prose is fine.
  - 11 mistakes without a hint.
  - 5 "names never drawn", which are Italian words or STACK's `EMPTYANSWER` (now allowed).
  - 1 engine refusal: `n(2a_1+(n-1)d)/2`, written as maths, not Maxima.
- None of the checks that matter to a teacher fired: a required form, decimals with an exact answer,
  a mistake equal to its answer.

So the plan's checks pay where a small model writes the plan's Maxima, and not on ours' prose plans. Ours
would profit only if its Planner wrote the form itself. That is a change to its job and to the plan editor,
and it would bring ours toward the small one's shape.

## Piece by piece

| Piece | In ours today | Can go? | How, and how much work | Evidence |
|---|---|---|---|---|
| Tidy Maxima, tidy CASText, the docs desk, the examples shelf | on | done | | ours 20/20 vs 17/20, varied set ×2 |
| `maxima_eval` | no | yes, not now | an `eval_maxima` tool for the AI author, which has tools already; medium | ours' failures by kind (late night): 0 of 9 failed rounds with the desk a Maxima function unknown or wrongly called |
| `choose_seeds` | no | **no (measured)** | on the built question and its tests, block-agnostic; small-medium | ours' 5 "right answer scored 0" rounds fail on every variant (a PRT that never runs, a forbidden function): no draw to drop (2026-11-06) |
| `mistake_check` | no | with work, not now | needs each mistake's description: the plan's FEEDBACK and the author's nodes; medium | ours' failures by kind (late night): 0 of 9 a named mistake off its node |
| `golden_examples` | no | no | step-shaped examples; ours has the examples shelf | |
| `nearest_question` | no | waits | a whole library question to adapt: the licences (#52) | |
| The plan library (and its words) | no | **yes, as is** | data both pipelines read | built today: 1,248 library + 154 bank plans |
| Similar questions for the Planner | **on (late night)** | done | `similar_questions` (`agents/similar_questions.py`) | small Planner: the question itself in the library lifted fidelity 0.885 → 0.955. Ours on Sonnet (below): plans unchanged on simple questions; the person told of a near-identical one |
| The plan reader's words in the examples search | no | **no (measured)** | the library's words added to `agents/examples_search.py`'s | 16 requests, on target in the top 8: 85 of 128 without, 77-82 with (late night) |
| The draft read back as a plan, in the review | **on (late night)** | done | `plan_reader.read_back` and the plan's tests against the nodes', in `summarize_build_result` | review bench: C3's undeclared Diff → AlgEquiv named 2 of 3 (0 of 3 before), no false alarm on C4 |
| The form, `problems()`, `plan_check` | no | not now | needs ours' Planner to write rows | measured above: style, not defects |
| `check_built` (plan against draft, by code) | no | not now | needs the form | |
| The planner bench and the simulated teacher | no | **yes, as is** | `--planner ours` runs today's Planner on any model | the way to ask the same question of ours: how small its Planner can be |
| The code-led conversation and its four agents | no | no | ours' Planner is prompt-led on a strong model | |

## Proposed order for ours (each measured before and after, on Michele's go)

1. **Similar questions for ours' Planner.** Small. It is the one piece the measure says helps a Planner,
   and the bench can measure it on ours.
2. **The plan reader's words in the examples search.** Small. It helps the desk in both pipelines.
   It touches `agents/examples_search.py`, which the HELM issue (#53) also touches: do them together.
3. **The draft read back as a plan, in the review summary.** Small. Measure it on the review bench.
4. **`choose_seeds` in ours**: Michele's decision.
5. **`maxima_eval` as a tool of the AI author.** Medium.
6. **`mistake_check` in ours.** Medium.

Not proposed: the form and its checks for ours. The measure shows they find style in ours' plans, not
defects. They would only pay with a Planner that writes rows, which is the small Planner.

## Done, 2026-11-05 (late night)

Michele: "Tutto come da tue raccomandazioni". The numbers and why are in the log entry "2026-11-05 (late night)".

1. **Similar questions for ours' Planner: on.** The `similar_questions` tool; the Planner writes English search
   words before its first draft, code searches again on the first saved draft (its GOAL and STRUCTURE). On set A
   with Sonnet the plans are as good with as without; what changes is that the person can hear the bank already
   has nearly this question. About 2 cents a plan.
2. **The library's words in the examples search: not taken.** Measured on 16 requests, no gain in any of four
   variants; reverted.
3. **The draft read back as a plan, and the plan's tests against the nodes': on.** The undeclared swap the review
   missed on 2026-10-20 now reaches the person 2 times in 3, with no false alarm on a clean draft.
4. **`choose_seeds`: Michele's decision.** The most common failure of ours' author, "the right answer scored 0"
   (5 of 9 failed rounds), is the kind it aims at.
5. **`maxima_eval` and 6. `mistake_check`: not now.** Ours' author showed neither of their failure kinds (0 of 9).

## Done, 2026-11-06

Michele: "fai passare tutto quello che si può, tutto quello che ha senso passare anche all'altra pipeline".
The numbers and why are in the log entry of 2026-11-06.

1. **A part with several boxes, read as one part: on in ours too.** The draft read back for ours' review groups
   a part's boxes by the text's labels, so a plan's "Part 2: x, y and z" is read back as part 2 with three
   boxes, not as parts 2, 3 and 4. On ours' varied-set builds of 2026-11-04, 6 of 20 have such a part. The
   review bench's ten cases have none, so its measure of the late night stands.
2. **`choose_seeds`: not taken (measured, $0).** Ours' 5 failed rounds of the kind "the right answer scored
   0" fail on every variant tried: a PRT that never runs under the model answers, or a forbidden function.
   Dropping draws can't fix those, and `choose_seeds` refuses to hide them by design.
3. **`maxima_eval` and `mistake_check`: still not now** (0 of 9 failures of their kinds).
