---
title: Simplification & ordering (simp)
summary: Controlling Maxima's simp flag for showing working, plus term ordering, unary-minus display, and the (a^x)^y gotcha.
covers: [maxima:simp, maxima:ordergreat, maxima:disp_parens, maxima:disp_select, maxima:lg]
source: on-demand/CAS/Simplification.md
---

# Simplification & ordering — cheat sheet

`simp` is Maxima's global simplify flag. With **`simp:false`**, `1+4` stays unevaluated — essential for *showing working* step by step. Set it in question options, at the end of question variables, or per-PRT.

## Selective control
- `ev(expr, simp)` simplifies one expression while `simp:false` globally.
- In CASText: `{@ 3/9, simp=false @}`, or `{@(simp:false, 3/9)@}` (sets simp for this and following expressions), or a `[[define simp="false"/]]` block.
- **Predicate functions and non-simplifying answer tests generally need `simp:false`** — but `ATAlgEquiv` always simplifies, so pair predicates with `EqualComAss` instead (see [Predicate_functions](Predicate_functions.md)).

## Gotchas
- **`(a^x)^y` is deliberately NOT simplified to `a^(x*y)`** — `ATAlgEquiv((a^x)^y, a^(x*y))` is false (the rule is unsound: `((-1)^2)^(1/2)=1≠-1`). To make it hold, `assume(a>0)`. This is by design, recorded in STACK's unit tests.
- **`ordergreat`/`orderless` run FIRST, before any assignment** — so their arguments are literal atoms; you can't pass a variable holding an atom (a randomly-named variable won't work). Only one such command per question; extras are silently ignored.
- **Unary minus displays as `4+(-3x)` instead of `4-3x`** in some tree structures. STACK's display auto-applies `unary_minus_sort` to fix the common product-with-negative case, but be aware when building expressions by hand.

## Display helpers (inert — remove before answer tests!)
- **`disp_parens(ex)`** — force parentheses in display (Maxima drops "unneeded" ones: `(a+b)+c` shows as `a+b+c`). `remove_disp_parens(ex)` undoes it.
- **`disp_select(ex)`** — highlight (red + underline) part of an expression; `select(pred, ex)` auto-highlights sub-trees matching a predicate; `select_apply(f, ex)` applies `f` to highlighted parts. `remove_disp(ex)` strips all inert display forms.
- **These are NOT algebraically equivalent to the plain expression** — a teacher answer using `disp_parens`/`disp_complex`/etc. must have them removed (e.g. in feedback variables) before any answer test.

## Logarithms to arbitrary base
Maxima has none — STACK adds `lg(x)` (base 10) and `lg(x,a)` (base a). No simplification rules; convert to natural logs via `ev(p, lg=logbasesimp)`. `algebraic_equivalence` removes non-natural-base logs automatically.
