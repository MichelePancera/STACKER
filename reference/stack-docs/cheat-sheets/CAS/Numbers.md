---
title: Numbers, floats & rounding
summary: STACK's constants, the trailing-zeros / binary-float traps, sig-fig & decimal-place display functions, and the decimal-separator option.
covers: [maxima:stackfltfmt, maxima:stackintfmt, maxima:significantfigures, maxima:dispdp, maxima:dispsf, maxima:stack_reset_vars]
source: on-demand/CAS/Numbers.md + on-demand/CAS/Numerical_rounding.md
---

# Numbers, floats & rounding — cheat sheet

## Constants
Maxima's are `%i, %e, %pi`; STACK also binds `e:%e`, `pi:%pi` (and optionally `i:%i`, `j:%i`). **To use `e` (etc.) as an abstract symbol, `kill()` is forbidden** — use `stack_reset_vars(true)` (must be the FIRST question-variable line, as on some Maxima it also resets `ordergreat`).

## The float traps (the whole reason numerical answer tests exist)
- **Maxima stores floats in binary, so base-10-exact calculations aren't exact.** `452-4.52*10^2 ≠ 0`, so **`ATAlgEquiv(452, 4.52*10^2)` is FALSE**. `1-(0.29+0.18+0.35)-0.18` ≈ `5.5e-17`, not 0. **Always use a [numerical test](../Authoring/Answer_Tests/Numerical.md) for floats**, never AlgEquiv.
- **Maxima truncates trailing zeros** internally (`0.01000`→`0.01`) and always prints a float with ≥1 decimal (`10`→`10.0`, indicating *type* not sig figs). **All input types except units truncate trailing zeros on display** — so to test significant figures, use the units input type with a unit-less teacher answer (it preserves the typed sig figs).
- **Rounding is Bankers' (round-half-to-even)** via Maxima `round`. STACK's `significantfigures(x,n)` instead rounds half *up*.

## Display of numbers (LaTeX)
- `stackintfmt` / `stackfltfmt` — printf-style format strings for integers / floats (persist; redefine each time). Defaults `"~d"` / `"~a"`. E.g. `stackfltfmt:"~e"` forces scientific; `"~,4f"` → 4 dp; `"~:d"` → comma-grouped; `"~r"` → words; `"~@r"` → Roman. (`~@r` can't go directly in CASText — a known bug; assign to a variable first.)
- `fpprec:20` / `fpprintprec:12` — working / printed digit precision.

## Decimal separator (comma)
Question option, or set `stackfltsep:","`. When active, list/set/function-argument separators become `;` (to avoid clashing with the decimal comma), and digit-group commas become spaces.

## Number functions & predicates
- `significantfigures(x,n)` / `decimalplaces(x,n)` — round to n sf / dp (return an integer when possible; `n=0` rounds to integer; negative `n` allowed).
- **Display** (inert, use last — not manipulated further): `dispdp(x,n)` (n dp with trailing zeros), `dispsf(x,n)` (n sf), `scientific_notation(x,n)` (needs `simp:false`). `remove_numerical_inert(ex)` strips them.
- Predicates (most need `simp:false`; see [Predicate_functions](Predicate_functions.md)): `real_numberp`, `lowesttermsp`, `simp_numberp`/`simp_integerp`/`simp_floatnump` (the `simp:false`-safe forms), `scientific_notationp`, `numexactp(sa,ta)` (compares only when the float is exact, e.g. `1/4`=0.25 but not `1/3`).
