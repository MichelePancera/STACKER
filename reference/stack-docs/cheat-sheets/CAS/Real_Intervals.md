---
title: Real intervals, sets & inequalities
summary: The oo/oc/co/cc interval functions, %union/%intersection, interval predicates, and how inequalities are handled and compared.
covers: [maxima:oo, maxima:oc, maxima:%union, maxima:intervalp, maxima:natural_domain, maxima:ineqprepare, input-type:algebraic]
source: on-demand/CAS/Real_Intervals.md + on-demand/CAS/Inequalities.md
---

# Real intervals, sets & inequalities — cheat sheet

## Intervals
Inert functions `oo(a,b)`, `oc(a,b)`, `co(a,b)`, `cc(a,b)` — `o`=open, `c`=closed end. `oc(-1,3)` displays as \((-1,3]\).
- **Join intervals with `%union`, not `union`** (Maxima's `union` needs sets; intervals aren't sets). Comes from `to_poly_solve`. `%union(oo(-inf,0),{1},oo(2,3))` mixes intervals and discrete points. `%intersection` likewise (STACK-added).
- **`%union` sorts its arguments** (unless `simp:false`), and sort puts `oo(-inf,a)` out of order — some functions return *lists* of intervals to preserve order.

## Predicates & manipulation
- `intervalp` (single simple interval), `inintervalp(x,I)`, `realsetp` (a definite real set — endpoints must be real numbers, so `oo(a,b)` is NOT a realset; use `realset_soft_p` to allow variables), `unionp`, `intersectionp`, `interval_subsetp(S1,S2)`, `interval_containsp(I,S)`.
- `interval_tidy(S)` (canonical form), `interval_connect`, `interval_intersect`, `interval_complement`, `interval_count_components`.
- `natural_domain(ex)` → inert `realset(x, %union(...))` (e.g. `natural_domain(1/x)`); a `realset` displays as \(x\not\in\{0\}\) when that reads better.

## Inequalities
- Non-strict operators are `>=`, `<=`. **Chained inequalities (`1 ≤ x ≤ 2`) are NOT allowed** — join with logical connectives: `x>1 and x<7`. **`and`/`or` become `nounand`/`nounor` in student answers**, so the teacher answer may need those noun forms too (see [Propositional Logic](../Topics/Propositional_Logic.md)).
- Comparison: `ineqprepare(ex)` rewrites to `ex>0`/`ex>=0`; `ineqorder(ex)` orders parts and drops duplicates (auto-applied by AlgEquiv when it detects inequalities); `make_less_ineq(ex)` normalises all to `<`/`<=` (needed for EqualComAss).
- **AlgEquiv turns inequalities into their solution SETS** (answer note `ATInequality_solver`) — so `a>1` = `x>1`; test syntactically if you need them distinct.

## Student-input gotchas
- **Students type `union`, not `%union`.** Malformed intervals (`oo(1)`, `oo(4,3)`) are rejected as invalid.
- **`[a,b]` is parsed as a LIST, `(a,b)` as `ntuple(a,b)`** — not intervals. Convert in feedback variables: `if listp(ans1) then cc(first(ans1),last(ans1))` / `if is(safe_op(ans1)="ntuple") then oo(first(ans1),last(ans1))`.
- Interval boundaries: `first(ans1)` / `last(ans1)`.
