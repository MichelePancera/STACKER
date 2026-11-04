---
title: Unsorted multi-input answers
summary: Grading several inputs where order is free — build a set, and the partial-credit score formula (with list_cancel for duplicates).
covers: [maxima:list_cancel, maxima:setdifference, concept:unsorted-multi]
source: on-demand/Specialist_tools/Unsorted_multi_input.md
---

# Unsorted multi-input answers — cheat sheet

When several inputs can be filled in any order (e.g. split `∫x²+sin(x)` into two `∫? dx` boxes), grade the **set** of answers, not per-position.

- Simplest: `sans: ans1+ans2` in feedback variables, then test `sans` equivalent to the target (EqualComAss) — but hard to give partial credit.

## Partial credit (the pattern)
For `n` required inputs, `m` missing, `w` unwanted, score `s = max(1 - (m+w)/(2n), 0)`:
```
/* question vars */  tas:{ta1, ta2}; 
/* feedback vars */
sans: {ans1, ans2};
missing:   setdifference(tas, sans);
notwanted: setdifference(sans, tas);
score: max(1 - (length(missing)+length(notwanted))/(2*length(tas)), 0);
```
PRT: use the `Sets` answer test (quiet) with `sans` vs `tas`, and assign `score` in **both** branches.

## Duplicates (e.g. repeated eigenvalues)
Sets collapse duplicates, so for a teacher answer like `[1,1,2]` use **`list_cancel([sans, tas])`** → `[missing, notwanted]` with duplication preserved. Caveat: `list_cancel` compares with Maxima's `is(ex1=ex2)`, **not** algebraic equivalence — so `x^2-1` and `(x-1)(x+1)` count as different. Pre-process the lists (`ratsimp`, or `trigsimp`/`trigrat`) if you need equivalence.
