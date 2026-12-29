---
title: Numerical input
summary: Requires a literal number; controls number-kind and decimal-place / sig-fig validity.
covers: [input-type:numerical, option:floatnum, option:intnum, option:rationalnum,
         option:rationalized, option:realnum, option:mindp, option:maxdp, option:minsf, option:maxsf]
source: on-demand/Authoring/Inputs/Numerical_input.md
---

# Numerical input — cheat sheet

Requires a number. Any expression containing a variable is rejected as invalid; **complex numbers (`i`, `sqrt(-4)`) are accepted**.

- **Function names are NOT forbidden by default** — `sin(pi/2)` counts as a number. To force a literal `1`, forbid `sin` via forbidden words.
- **Preserves trailing zeros** (`0.00100` keeps them) — unlike algebraic input / Maxima default, which strips them. This is why decimal-place / sig-fig checks live here.
- `mindp`/`maxdp`/`minsf`/`maxsf` can *only* apply to a single number in this input type, not in an algebraic input. `forbidfloat` works in either.

## Options (Extra options field, comma-separated — must NOT depend on question variables)

| Option | Requires |
|---|---|
| `floatnum:true` | a floating-point number (Maxima `floatnump`) |
| `intnum:true` | an explicit integer — `6` valid; `2*3`, `12/2` invalid |
| `rationalnum:true` | a fraction (STACK `rational_numberp`) — **integers excluded** |
| `rationalized:true` | fraction denominators free of surds and \(i\) |
| `realnum` | a real number: `sqrt(2)`, `pi`, `-3/4` valid; `i`, `sqrt(-4)` invalid. **From STACK 4.14.0; before that it is ignored with no error**, so where the version isn't known use the `validate_numeric` of [Matrix input](Matrix_input.md) (both checked on 4.13 and 4.15, 2026-12-29) |
| `mindp:n` / `maxdp:n` | at least / at most `n` decimal places |
| `minsf:n` / `maxsf:n` | at least / at most `n` significant figures |

- Cannot combine decimal-places with significant-figures options (even min-of-one, max-of-other).
- `mindp=maxdp=n` (or `minsf=maxsf=n`) ⇒ student told to type exactly `n`.
- Sig-fig ambiguity (does `100` have 1 or 3 sf?) ⇒ student given the benefit of the doubt.
