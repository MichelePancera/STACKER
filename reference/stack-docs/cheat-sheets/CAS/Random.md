---
title: Random objects
summary: STACK's seeded random generators for numbers, lists, sets, and matrices, and how to randomise reliably.
covers: [maxima:rand, maxima:rand_with_step, maxima:rand_with_prohib, maxima:rand_selection,
         maxima:random_subset, maxima:random_permutation, maxima:rand_matrix]
source: on-demand/CAS/Random.md
---

# Random objects — cheat sheet

Randomisation is **seeded**: a given student always sees the same variant. All the functions draw from one sequence, so adding, removing or reordering a call **changes every variant** of a question in use. So **test every variant** — don't leave correctness to chance.

## `rand`
- `rand(n)` → integer **0 … n−1** (off-by-one trap: for −3…3 use `rand(7)-3`). **`rand(0)` is an error**; when `n` may be 0, `rand_zero(n)`.
- `rand(n.0)` → float 0…n. For fixed dp, prefer `float(rand(1000)/1000)`.
- `rand([a,b,...])` → random element of a list; `rand({a,b,...})` → of a set.
- `rand(matrix(...))` → applies `rand` element-wise.

## Ranged / constrained
- `rand_with_step(lo,hi,step)` (alias `rand_range`) → from `{lo, lo+step, …}`. E.g. `rand_with_step(-5,5,2)` → \(\{-5,-3,-1,1,3,5\}\).
- `rand_with_prohib(lo,hi,[forbidden])` → integer in `[lo,hi]` excluding the list (entries may themselves be random). **If the list excludes everything it returns `[]`, with no error.** E.g. a non-zero matrix: `matrixmap(lambda([ex],rand_with_prohib(-5,5,[0])),zeromatrix(5,5))`.
- `rand_selection(ex,n)` / `rand_selection_with_replacement(ex,n)`; `random_subset(u)`, `random_subset_n(u,n)`, `random_ne_subset(u)`; Maxima's `random_permutation`.

## Randomise WITHOUT conditionals / loops
The seed replays generation *every* time — loops risk timeouts. Enumerate cases or select from a list instead:
- small prime: `p: rand([2,3,5,7,11,13,17,19]);`
- object + data together: `[p,g]: rand([["Mercury",3.61],["Earth",9.81],["Mars",3.75]]);` (destructures like `p:"Earth"; g:9.81;`).
- Maxima array indexes start at **1**, but `rand(n)` can return **0** — offset when indexing.

## Structured random matrices
`stack_include("contribl://rand_matrix.mac");` then e.g. `rand_invertible(3)`. The seed constant is `stack_seed`.
