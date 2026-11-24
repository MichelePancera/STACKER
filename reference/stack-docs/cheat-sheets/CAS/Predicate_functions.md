---
title: Predicate functions
summary: The type/form predicates STACK adds to Maxima, the simp:false requirement, and building form-predicates for "does it look right".
covers: [maxima:lowesttermsp, maxima:polynomialp, maxima:variablep, maxima:linear_combination_p, maxima:linear_term_p, maxima:rationalized]
source: on-demand/CAS/Predicate_functions.md
---

# Predicate functions — cheat sheet

Predicates return `true`/`false` and (Maxima convention) end in `p`. They're central to STACK — establishing a property IS the assessment. Use one in a PRT via `AlgEquiv(predicate(ex), true)`.

## Silent-failure gotcha
- **Most STACK predicates require `simp:false`** — and `ATAlgEquiv` always simplifies its arguments. So test a predicate with **`EqualComAss(pred(ex), true)`** (or `CasEqual`), NOT AlgEquiv, or simplification will change `ex` before the predicate sees it. Same for `ex` itself: pass the input (`ans1`), not a feedback variable the PRT already simplified ([Form](../Authoring/Answer_Tests/Form.md)).
- **`numberp` returns FALSE for symbolic numbers** (`sqrt(2)`, `pi`, `i`) and fails under `simp:false` — use `real_numberp` / `simp_numberp` instead.

## Useful predicates
- **Maxima core**: `floatnump` (use STACK `float_floatnump` for simp:false), `numberp`, `setp`, `listp`, `matrixp`, `polynomialp(ex,[v])`.
- **STACK type**: `variablep` (atom, not a number/`i`/string), `equationp`, `inequalityp`, `functionp` (a `:=` definition), `expressionp` (not matrix/list/set/equation/function/inequality), `rational_numberp` (a fraction — integers excluded; use `rational_numberp(ex) or simp_integerp(ex)` for true rationals), `lowesttermsp`, `complex_exponentialp` (needs simp:false), `imag_numberp`.
- **List predicates**: `element_listp(ex,l)` (lists lack `elementp`), `all_listp(p,l)`, `any_listp(p,l)`; plus core `sublist(l,p)`.
- **Form**: `expandp` (equals its expanded form), `factorp` (equals its factored form — but to check "is factored" use the [FacForm](../Authoring/Answer_Tests/Form.md) test), `continuousp`/`diffp` (rely on `limit` — unreliable).

## Building "does it look right" predicates
- `linear_term_p(ex, p)` — `ex` is a product of one `p`-satisfying expression and real numbers.
- `linear_combination_p(ex, p)` — `ex` is a linear combination of `p`-satisfying terms.
Compose them for robust form-checking (more reliable than `SubstEquiv`, which trips on sign: `A*sin(t)+B*cos(t)` vs `A*sin(t)-B*cos(t)`):
```
simpletrigp(ex):= if (ex=cos(t) or ex=sin(t)) then true else false$
linear_combination_p(ex, simpletrigp)  /* matches sums of sin(t),cos(t) */
```

## Related (not a predicate)
`rationalized(ex)` — checks all fraction denominators are free of surds / `i`; returns `true`, else the *list* of offending denominators (good for feedback).
