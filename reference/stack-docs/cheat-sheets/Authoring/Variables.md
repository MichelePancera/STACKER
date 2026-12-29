---
title: Variables (question variables & feedback variables)
summary: The two KeyVal fields — assignment syntax, the student-can't-use-QV-names rule, context-variable preamble (texput/assume), and creating variable names.
covers: [maxima:texput, maxima:assume, maxima:stack_var_makelist, maxima:orderless]
source: on-demand/Authoring/Variables.md
---

# Variables — cheat sheet

Two KeyVal fields define Maxima variables: **question variables** (QV, evaluated when a variant is built) and **feedback variables** (FV, one per PRT, evaluated before the answer tests). Assignment is `name : value;` — Maxima uses `:` for assignment and `:=` only for function definition (`f(x):=x^2`). Separate items by newline or `;`.

## Silent-failure gotchas
- **A student may NOT type any variable name you defined in the QV** — their answer is rejected as invalid. So don't use a QV name the student needs: in an integration question never name a QV `c` (blocks the student writing `+c`). Use "allowed words" to whitelist one deliberately.
- **Except a name STACK lets every student type** (Greek letters `mu`, `theta`, `lambda`...; function names `sum`, `exp`, `factor`; `deg`, `tr`, `np`, `num`): it is NOT blocked, and a student who types `mu` is given the value of your `mu`. Name it `mu1`. From STACK 4.15.0 the question gets a warning and the STACK-API runs none of its tests. Maxima's settings (`logabs:true`) get the same warning on 4.15.0.
- **Never define an FV with the same name as an input** (`ans1:exdowncase(ans1)` — don't). When an answer test's SAns/TAns field is *exactly* an input name, STACK uses the raw typed value (preserving trailing zeros etc.); an FV redefinition silently corrupts that. Use a new name (`ansmod1: ...`).
- **`concat` is forbidden** for building variable names — use `stack_var_makelist(k, 5)` (numbers from 0; `rest(stack_var_makelist(k,6))` to start at 1).

## Context variables (the QV preamble)
Certain commands, if placed in the QV, affect *every* part of the question including how student input is validated. Mark the preamble's end with the constant **`%_stack_preamble_end;`** — anything before it is a context variable:
- **`assume(a>0)`, `declare(...)`** — e.g. `assume(a>0)` lets `AlgEquiv` accept `sqrt(a^2)=a` (normally `=|a|`).
- **`orderless` / `ordergreat`** — ordering; each may appear at most once per question.
- **`texput`** — custom LaTeX display for a function/atom. Students *can* use function names defined in the preamble (e.g. `vec(ex):=stackvector(ex);`), though not variable names.

```
texput(hat, lambda([ex], sconcat("\\hat{", tex1(first(ex)), "}")));  /* input hat(x) shows as x̂ */
```
A `texput` lambda takes ONE argument and splits it inside with `args`; guard argument count (`if length(ex)<4 then ...`) so a half-typed input doesn't error for the student.

## Scope
QV values reach every CASText field, input teacher-answers, the question note, general feedback, and all PRT fields — but **NOT** a student's live input validation, unless exposed via context variables. FV values reach that PRT's answer tests and feedback only. C-style `/* comments */` are allowed.
