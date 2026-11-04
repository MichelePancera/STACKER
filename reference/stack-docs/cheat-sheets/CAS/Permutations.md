---
title: Permutations (product of disjoint cycles)
summary: The canonical-form pattern for grading a permutation written as disjoint cycles (no built-in type, so pre-process to a definite form).
covers: [maxima:perm_min_first, concept:canonical-form]
source: on-demand/CAS/Permutations.md
---

# Permutations — cheat sheet

There's no built-in permutation type, so grade "write this permutation as a product of disjoint cycles" by **pre-processing the student's answer into a canonical form**, then comparing sets. This is the general pattern whenever equivalence isn't a built-in: normalise, then AlgEquiv.

- Ask for a list of cycles including one-cycles: `(1)(2 3)` → `[[1],[2,3]]`.
- Cycles are order-invariant *within* (`[2,3,4]`≡`[3,4,2]`) and *between*. Fix within-cycle order by rotating so the smallest element leads:
```
perm_min_first(ex) := block(
    if length(ex)<2 then return(ex),
    if is(first(ex)<apply(min, rest(ex))) then return(ex),
    return(perm_min_first(append(rest(ex), [first(ex)]))) );
```
- In feedback variables: `sa1: maplist(perm_min_first, ans1);` then compare **`setify(sa1)`** with the similarly-processed teacher answer via AlgEquiv (quiet). `setify` handles the between-cycle order.
