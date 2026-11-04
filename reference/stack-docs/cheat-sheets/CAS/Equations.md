---
title: Asking students to solve equations
summary: The correctness-vs-completeness pattern — substitute don't compare-to-a-set — plus repeated roots and the aligned display environment.
covers: [maxima:solve, maxima:aligned, answertest:GT]
source: on-demand/CAS/Equations.md
---

# Solving equations — cheat sheet

When a student gives a list/set of solutions, check two SEPARATE properties, and **do NOT just AlgEquiv against the set of correct answers**:
1. **Correct** — every element the student gave satisfies the equation.
2. **Complete** — every actual solution is in their list.

## The pattern
Question variables:
```
p:2*x^2+11*x-5/4;
ta:setify(maplist(rhs, solve(p,x)));   /* set of solution numbers */
```
Feedback variables — substitute each student answer into the equation:
```
sans:listify(ans1);
listans:maplist(lambda([ex], ev(p, x=ex)), sans);   /* what p becomes at each answer */
zl:makelist(0, length(listans));                     /* a list of zeros to compare against */
```
- **Correctness node**: `AlgEquiv(listans, zl)` with `quiet=yes` (they all substitute to 0). Pick out wrong ones for feedback: `we: sublist(sans, lambda([ex], not(algebraic_equivalence(ev(p,x=ex),0))))`.
- **Completeness node**: the empty set passes correctness, so also test `ATGT(length(ta), length(fullratsimp(sans)))` — true means the student missed solutions.
- Randomly-chosen variable name: add an extra eval, `ev(p, ev(v=ex))`.

## Repeated roots
Sets auto-drop duplicates under simplification. If you want students to enter repeated roots, set **Auto-simplify = No** in the PRT (else you lose solutions), then compare `length(ans1)` to the correct count with `EqualComAss`. Use `length(fullratsimp(ans1))` if you instead want the count of *distinct* roots.

## Displaying equations aligned
`{@aligned([lhs, stackeq(rhs)], ...)@}` uses LaTeX `\begin{aligned}` to line up on `=`:
```
eq1:[x^2+2=3, x^3=4];
eq2:apply(aligned, map(lambda([ex],[lhs(ex),stackeq(rhs(ex))]), args(eq1)));
```
`lrparens("l", ex, "r")` gives fine `\left`/`\right` bracket control (first/third args must be valid LaTeX bracket strings).
