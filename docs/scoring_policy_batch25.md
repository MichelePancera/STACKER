# Scoring policy — Batch25 (Trieste Linear Algebra)

**Status: APPLIED to a frozen snapshot, awaiting review.** Written 2026-09-07.
All 32 Batch25 questions have been edited and validated against the local
STACK-API in `C:/Users/ACER/batch25-work/` — see that folder's `README.md`.
Nothing is in the bank or on GitHub; the edits land when gitsync exists.

The first draft of this document was written from the 23 questions in the
`linear-algebra-stack-test` clone. It is now based on the full Moodle export of
2026-09-07, which has all 32.

This exists because "make the scores consistent" is undefined until we write
down what consistent *means*. Once it is agreed, the edits are mechanical and
reviewable as one table instead of 33 files.

---

## Why anything needs changing

Audit of the 23 local Batch25 questions, as they stand today:

- **Every PRT is worth 1.** A one-click concept-check dropdown carries the same
  weight as the hardest computation in the question. Only four PRTs anywhere in
  the batch are weighted at all (`prt_cc` at 0.25 or 0.5, added in earlier
  review rounds).
- **`defaultgrade` is arbitrary** — 1, 2, 4, 5 and 8 all appear, with no pattern
  and no relation to the number or difficulty of the parts.
- **`penalty` is inconsistent** — 0.1 on most, 0 on U07.05, U3.08 and U4.06.

## The policy

### 1. Question total: `defaultgrade = 1`, always

The bank value is close to meaningless in practice: when a question is placed in
a quiz, Moodle sets the mark for that slot, and STACK scales the PRT scores to
whatever that is. So the *ratios between the parts* are the only thing the
question itself controls, and that is where all the meaning should live. Setting
every question to 1 removes a number that currently looks significant and isn't.

*Alternative considered:* make `defaultgrade` the sum of the PRT values, so the
bank shows the "natural" size of the question. Rejected — it duplicates
information that is already in the PRT values, and it drifts the moment a part
is added.

### 2. Part weights: small natural numbers, roughly by difficulty

Each PRT's `<value>` is a small natural number saying how much this part is worth
*relative to the other parts of the same question*. Not a measurement — a
judgement, and a rough one is fine.

| value | for |
|---|---|
| **1** | a routine step: a single short computation, one dropdown, a true/false |
| **2** | a real piece of work: a computation with several stages, a derivation |
| **3** | the heavy part: the main object the question is actually about |

**Fractions stay where they earn it.** A concept-check MCQ bolted onto a
computational question (the existing `prt_cc` pattern) is a comprehension nudge,
not a part of the exercise, and 0.25–0.5 says that better than 1 does. The rule
is: whole numbers for the question's real parts, fractions for asides.

Nothing has to sum to anything. STACK divides by the total, so only the ratios
matter — which is exactly why this can stay imprecise without being sloppy.

### 3. Penalty: `0`, everywhere

**Decided by Michele, 2026-09-07.** No deduction for a wrong attempt, on any
question in the batch. This also settles Dani's open question on U9.07 ("check
that penalty 0.1 has no effect if the question is inside a quiz") by removing the
thing being asked about.

**Setting the question's `<penalty>` to 0 does not do this.** A PRT node's own
`<truepenalty>` / `<falsepenalty>` overrides the question default, and this batch
carries both literal `0.1` and *computed* penalties held in Maxima variables —
`lpen`, `ppen`, `ppenA`, `ppenB`, `ppenC`, across U4.06, U7.03, U7.04, U7.05,
U7.08 and U9.06. U4.06 went on deducting 0.1 after its question penalty was
zeroed; the qtests caught it. So "penalty 0" means zeroing every non-empty node
penalty as well. An empty element means "inherit" and is left alone.

### 4. Follow-through: full marks

Standing rule, unchanged: a later part that is *correct given the student's own
earlier wrong answer* scores full marks for that part, not half. An error is
counted once, where it was made. Older questions still carrying 0.5 for this get
converted as we go.

**Where it applies.** 18 of the 32 already had it. Of the 14 without: four are
single-PRT questions where there is no later part to carry anything into
(U2.19, U7.10, U7.12, U9.08); about seven ask genuinely independent things of
the same data. Only **U5.07 and U4.06** are guided chains where a later box is
*determined* by an earlier one, and those are the two that gained it.

**The shape, in every case.** The existing test against the teacher's answer is
left exactly as it was, and its mark-losing branch now continues into one new
node instead of ending:

| path | score | what the student sees |
|---|---|---|
| matches the teacher's answer | full | unchanged |
| matches what follows from their **own** earlier answer | full | "the error is counted once, at the earlier step" |
| neither | 0 | the message the question already gave |

A correct answer therefore still takes exactly the path it took before. The
author's "you are wrong" wording **moves** onto the new node rather than being
copied — both nodes' feedback is concatenated along a path, so leaving it in
place would contradict the carried-forward message on the same screen.

**The price, measured not assumed.** STACK runs a PRT only when *every* input it
mentions has been answered, and follow-through means mentioning the earlier
input. So a student who leaves Step 1 blank and answers Step 2 correctly now
scores nothing for Step 2, where before they scored the mark. That is why this
is confined to explicitly guided chains: the cost falls only on someone who
skipped a box they were told to fill in. `allowempty` would remove the cost, but
STACK's own docs warn against routine use and it changes what "blank" means for
every PRT reading that input — not worth it here.

**Not done, deliberately: U7.03.** Its parts (a) and (b) are two renderings of
the *same data given in the stem*, not a computation chain — (b) can be answered
without touching (a). Linking them would mean a student who answers (b) alone
gets nothing for it, in exchange for an arguable gain. Worth overruling if you
disagree; it is one entry in `follow_through.json`.

### 5. Parsons proofs: graded on edit distance

Batch25's proof questions grade the block ordering all-or-nothing today. They
move to partial credit based on how far the ordering is from correct — the
mechanism, and the measurements behind it, are in
[`Proof_assessment.md`](../reference/stack-docs/cheat-sheets/Specialist_tools/Drag_and_drop/Proof_assessment.md).

The part's `<value>` is chosen from the table in §2 like any other part; the
proof's *internal* partial credit is the formula in §6, and the two compose.

**Why the PRT nodes say `AlgEquiv`, not STACK's built-in `Levenshtein` test.**
Opening one of these questions in Moodle's answer-test dropdown shows
`AlgEquiv`, which can look like a mismatch when the whole point is an edit
distance. It isn't: the distance is computed in the feedback variables, by
`proof_assessment` (see `Proof_assessment.md`), *before* any node runs — the
nodes then just check the resulting number (`pd = 0`? `is_empty`?), which is
an ordinary AlgEquiv comparison. STACK's own `Levenshtein` answer test is a
different, generic tool: it compares one submitted string to one fixed target
string, character by character, with a tolerance. That is the right choice
when a proof has exactly one correct order — see `infinitude_of_primes_parsons_proof`
in the test bank, which uses it that way. It is the wrong choice here because
two of the six proofs have steps that legitimately commute — U4.11 accepts 6
orderings, U9.07 accepts 12 (measured with `length(proof_alternatives(ta))`,
`batch25-work/roster.py`) — and a single fixed target string can't express
"more than one order is fully correct," so it would dock marks for a valid
alternative ordering as if it were a mistake. The other four accept exactly
one order, and for them the two tests would agree; one mechanism for all six
is still the right call.
`proof_alternatives` builds the *set* of valid orders first, and
`proof_assessment` measures the true minimum number of moves against
whichever one the student is closest to — string Levenshtein against one
reference can't do that.

### 6. The Parsons cutoff: `pmin`, one editable number

**Decided by Michele, 2026-09-07:** there must be a threshold below which a
proof scores 0, and it must be easy to change.

It lives in the feedback variables as a single line, `pmin: 0.5;`, and it is
expressed in the same units as the mark — a fraction of full credit. So the
sentence it encodes is "a proof worth less than half is worth nothing", which is
the claim worth arguing about, and changing it means editing one number.

At `pmin: 0.5` on a 9-block proof: a slip or two keeps most of the marks (0.889,
0.778), four misplaced blocks still earns 0.556, five earns nothing, and a
reversed proof earns nothing. Measured, not predicted.

Raise it toward 1 for stricter marking (at 1 it is all-or-nothing again); lower
it for a longer tail. **Use the same value across the whole bank** so students
meet one consistent rule.

---

## Decisions taken

**No value of 4 — the scale stops at 3.** (My call, delegated by Michele
2026-09-07.) Three reasons. The usable range is already about twelvefold, since
fractional asides start at 0.25 and real parts top out at 3 — extending upward
buys precision this exercise explicitly does not want. Every extra rung is
another judgement to make, multiplied across 33 questions and their parts, and
the cost of that is real while the benefit is invisible to students. And a part
that genuinely feels like four routine steps is usually a sign the question
should be split, not that the scale is too short.

The escape hatch: if a question in the batch really cannot be expressed in
0.25–3, that is worth raising as a question about the question, not resolving
silently with a 4.

## What this does not touch

The maths, the wording, the randomisation, and the open review comments in the
tracker. Those are separate work with separate reviewers. This pass changes
weights, penalties and the Parsons grading mechanism only — deliberately, so the
diff stays small enough to review while the questions are still being revised
around it.

## Applying it

Done, against the 2026-09-07 export, in `C:/Users/ACER/batch25-work/`:

1. The batch resolves to **32 distinct questions** (33 tracker rows; one row is
   an ID-less duplicate of TS.AL.U2.20). Matching is on `idnumber`, not name —
   the tracker's "Nome domanda" is free-text description for about half the rows.
2. `weights.json`, `qtest_score_fixes.json`, `near_miss_qtests.json`,
   `node_feedback.json` and `follow_through.json` hold every judgement;
   `apply_policy.py` holds none. Reviewing the decisions means reading five data
   files; disagreeing with any of them is a data edit, not a code change.
3. All 32 edited and re-tested: **all 32 run clean**, and all 32 pass the bank's
   import-safety check. U4.08's 2 long-standing failures turned out to be wrong
   *expectations* rather than wrong grading, and are corrected — see below.
4. Five questions — U4.07, U4.09, U4.11, U5.09, U9.07 — **could not be tested at
   all** before this change and now can.
5. **51 terminal mark-losing branches said nothing**, across 15 questions. All
   now carry a message that names the operation or criterion at issue and points
   at the definition, without giving the answer. Count is 0.
6. **Four follow-through branches** added (§4), each with a regression qtest
   submitting a plausible earlier mistake plus the answer that follows from it.
7. **U4.08's 2 failing qtests fixed.** Not a grading bug: the question scored 1,
   as expected, but case 1 expected the answer note `prt2-1-T` while a correct
   answer legitimately ends at `prt2-3-T`. Both `prt2` and `prt4` carry a third
   node that a correct answer passes into, whose only job is to pick the
   feedback (its true branch adds 0, its false branch sets 1 — the mark is 1
   either way), and the cases were written as if node 0 were terminal.

Still to do, once gitsync exists: re-run against the synced files, diff against
the finished versions, one PR, then tracker columns **S "Scores Checked"** and
**T "Levenshtein implemented"**.

## What the run taught

Both of these cost real time and are worth not re-learning:

- **A qtest's expected answer note is matched against the LAST note in the
  path** — not the whole path, and not "appears anywhere in it". Measured with
  `probe_note_match.py` after two observations in this project appeared to
  contradict each other. So inserting a node *ahead* of the terminus is safe,
  but a node the tree passes *through* invalidates every case written as if it
  were the end — which is exactly what had been failing in U4.08 all along.
- **Answer notes renumber when you insert a node.** Adding the empty-submission
  guard ahead of the distance test shifts every qtest's `expectedanswernote`, and
  the score can still be right while the case fails. The mapping is structural,
  not observational — see `remap_answernote` in `apply_policy.py`.
- **A new node's feedback does not replace the old node's — it adds to it.**
  Both messages appear on the same screen, in path order. So re-routing a
  mark-losing branch into a new node means *moving* its wording, not leaving it.
- **A branch that can never be taken is not a silent branch.** Three separate
  miscounts came from the same place: a test comparing something with itself has
  a dead false branch; a score held in a Maxima variable still loses marks; and
  a score of 0 in mode `+` adds nothing, so it loses none. Read without the
  score *mode*, that last one looks like an inverted grading bug.
- **`stackcheck.py`'s `strip_lang` only understands single-quoted `code='en'` /
  `code='it'`.** U4.09 writes `code="en,other"`; stripping unwrapped its Italian
  blocks and left its English ones, manufacturing a language error that made the
  API refuse to run any test on a perfectly good file. `/test` does not need the
  text reduced to one language — send the file as it stands.
