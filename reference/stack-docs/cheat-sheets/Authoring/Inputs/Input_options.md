---
title: Input options (shared + extra)
summary: The options common across input types, and the "Extra options" field gotchas (allowempty, simp, consolidatesubscripts, manualgraded, ...).
covers: [option:allowempty, option:simp, option:hideanswer, option:consolidatesubscripts,
         option:checkvars, option:nounits, option:monospace, option:manualgraded, option:align,
         option:insertstars, option:strictsyntax, option:forbidfloat]
source: on-demand/Authoring/Inputs/Input_options.md
---

# Input options — cheat sheet

Two places set options: the named form fields (box size, forbidden words, must-verify, show-validation, check-type, ...) and the free-text **Extra options** field (comma-separated). Not every option applies to every input — the source has the full matrix. The traps below are the ones nothing else catches.

## Silent-failure gotchas
- **`manualgraded:true` makes the WHOLE question manual-grade**, not just that input. Freetext inputs default to `manualgraded:true` — so one freetext input silently turns the whole question manual. Every other input defaults to `false`.
- **`allowempty` changes what an empty answer becomes**, per type: algebraic → the atom `EMPTYANSWER`; string → `""`; textarea → `[EMPTYANSWER]`; matrix → same-size matrix of `null`; checkbox → `[]`. Your PRT must then handle that value. Use it only for genuine edge cases (the docs warn strongly against routine use) — you can no longer tell "actively left blank" from "deleted their answer".
- **`simp` (extra option) simplifies the student's answer at validation** — but a PRT still sees the unsimplified value unless you `ev(ans1, simp)` explicitly.
- **`consolidatesubscripts`**: `a1` and `a_1` are *different* Maxima atoms and not algebraically equivalent. This option rewrites student `M_1`→`M1` (only the pattern `letters_digits`). The teacher must author the correct answer and PRT in the `M1` form.

## Other extra options
| Option | Effect |
|---|---|
| `hideanswer` | don't show the "teacher's answer" (for inputs storing state, e.g. JSXGraph/GeoGebra config). |
| `nounits` | stop this input parsing its variables as units (needed when the question declares units but this input shouldn't use them). |
| `checkvars:n` | flag spurious (bit 1) / missing (bit 2) variables vs the teacher answer; `checkvars:3` = both. |
| `validator:fn` / `feedback:fn` | bespoke author-defined validation / extra validation message — see [Validator](../../CAS/Validator.md). A validator acts as a guard clause so the PRT need not type-check. |
| `monospace` / `align:left|right` | display font / alignment of the student's entry. |

`forbidfloat`, lowest-terms, forbidden/allowed words, insert-stars and strict-syntax are set via the named fields — see [Input syntax](Input_syntax.md) for the syntax-parsing ones.
