---
title: STACK's Maxima (types, aliases, deconstruction)
summary: Only what STACK changes about Maxima — the object types, safe_op, the aliases/forbidden functions, and sequence/ntuple.
covers: [maxima:safe_op, maxima:ntuple, maxima:sequence, maxima:lambda, maxima:exdowncase, maxima:zip_with, concept:types-of-object]
source: on-demand/CAS/Maxima_background.md
---

# STACK's Maxima — cheat sheet

(A capable model knows Maxima; this sheet is ONLY what STACK adds/changes/forbids. Assumes "Minimal Maxima".)

## Types of object (STACK cares about these)
Everything is an *atom* (integer/float/string/name — `a_1` is an atom, `_` isn't an operator) or an *expression* (operator + args). STACK distinguishes: **equations, inequalities, sets `{}`, lists `[]`, matrices, logical expressions (`x=1 or x=2` — unique to STACK), and "expressions" (everything else)**. Each has a [predicate](Predicate_functions.md). This is the type system `SameType` and validation lean on.

## Deconstructing expressions
- **`op(ex)` is unsafe** — errors on atoms, sometimes returns a string, and mis-reports unary minus (`op(-1/(1+x))` is `-`, not `/`). **Use `safe_op(ex)`** (always a string, `""` for atoms) and `get_safe_ops(ex)` / `get_ops(ex)` (set of all operators — e.g. to detect any multiplication).

## Aliases & redefined functions
- `simplify(ex) := ev(fullratsimp(ex), simp)`; `int := integrate`; `|x|` is an alias for `abs(x)` (and `abs(x)` displays as \(|x|\)).
- **Use `plot`, NOT `plot2d`** (server file handling — see [Maxima_plot](Maxima_plot.md)); **use `rand`, NOT `random`** (seeded per-student — see [Random](Random.md)).
- `ln` = natural log, `lg` = log base 10 (can't redefine `log` to base 10).

## Forbidden / restricted
- **`kill()`** (use `stack_reset_vars(true)`), **`define()`** (use `f(x):=...` or `f:lambda([x],...)`), **`concat`** for names (use `stack_var_makelist` — see [Variables](Variables.md)). `makelist` needs `simp` — `ev(makelist(...),simp)`.

## Handy STACK commands
`factorlist(ex[,true])` (but test factors via `remainder(ex,f)=0`, not list membership), `zip_with(f,a,b)` / `zip_with_matrix(f,A,B)`, `divthru(ex)` (polynomial + proper fraction), `exdowncase(ex)` (lowercase all variables — forgive wrong case before an answer test), `comp_square(ex,v)`, `degree(ex,v)` (Maxima lacks it; also `hipow`).

## Sequences & n-tuples (STACK inert display types)
Maxima has lists `[]` and sets `{}` but no tuples/sequences. STACK adds:
- **`ntuple(1,2,3)`** → displays `(1,2,3)`. **Student input `(1,2,3)` is auto-filtered to `ntuple(1,2,3)`** (bare `(a,b,c)` would be Maxima's `block`). No operations defined on ntuples — for vectors students should use matrix syntax. `ntuplep`, `ntupleify`.
- **`sequence(1,2,3)`** → displays with no brackets; `dotdotdot` → \(\ldots\) (students can't type it). `sequencep`, `sequenceify`.
- **Convert back to a list with `args(...)` before any PRT test** — `ntuple(1,2,3)` is NOT AlgEquiv to `[1,2,3]`.
- `stack_disp_comma_separate(L)` → comma-joined string without braces (for JS/JSXGraph; don't use `sequenceify` for JS).
