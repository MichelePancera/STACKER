---
title: Equivalence reasoning (input, assessment & maths)
summary: The line-by-line reasoning input — what's rejected as non-equivalent, teacher-answer noun forms, the EquivReasoning/EquivFirst tests, and the options.
covers: [input-type:equiv, answertest:Equiv, answertest:EquivFirst, maxima:stackeq, maxima:stacklet, maxima:stack_disp_arg, option:assume_pos, option:assume_real]
source: on-demand/Specialist_tools/Equivalence_reasoning/{Equivalence_input,Equivalence_assessment,Equivalence_reasoning}.md
---

# Equivalence reasoning — cheat sheet

Captures a student's line-by-line working, assessing that each line is equivalent to the previous. Result is a **list** of expressions (no sets/lists/matrices per line). Two modes: rewriting equivalent *expressions* (no `=` needed) and solving *equations*.

## What it rejects (non-equivalence)
- **Squaring both sides, taking square roots, multiplying by/cancelling possibly-zero terms** — all rejected as not equivalence-preserving (surprises students). Domain enlargements (e.g. losing `x≠0`) are *quietly condoned* but flagged.
- Students must use correct connectives: `x=1 or x=2` (not `x=1,2`, not `x=1 and x=2`). `and`/`or` become `nounand`/`nounor`.
- An expression without `=` is assumed to be `... = 0`.

## Author notes (traps)
- **Teacher answer and syntax hint MUST be lists.** `[[validation:ans1]]` position is ignored (validation shows next to the textarea). Use `last(ans1)` for the final answer.
- **In the teacher answer/worked solution, use the prefix `stackeq` for `=`-led lines, and `nounor`/`nounand`** (not `or`/`and`):
```
ta:[p=0, (v-n1)*(v-n2)=0, v-n1=0 nounor v-n2=0, v=n1 nounor v=n2]
```
- **`let v=a`** — a student can assign a value (internally `stacklet(v,a)`); filter them out with `sublist(ans1, lambda([ex], safe_op(ex)="stacklet"))`.

## Assessment
- **EquivReasoning** — all lines algebraically equivalent. **EquivFirst** — also checks the first line matches the teacher's first line (EqualComAss). Set the same options on the test as on the input.
- **Options** (extra-options field, and also set in *question options* to affect the answer test): `assume_pos` (positive vars — condones squaring/rooting, `x=±2`→`x=2`), `assume_real` (`x=1`≡`x^3=1`), `calculus` (early-stage; constants of integration not checked), `firstline` (force/hint the first line), `hideequiv`, `hidedomain`, `comments`.
- **Repeated roots**: `(x-3)^2=0` is accepted as equivalent to `x=3` "(Same roots)" — since logical `or` is idempotent, multiplicity notation has no consensus.
- Display a worked solution with `stack_disp_arg(ta[, showlogic, showdomain])`; find whether a required intermediate step appears with `stack_equiv_find_step(ex, exl)` (uses EqualComAss, strips `stackeq`; `emptyp` → missing).
