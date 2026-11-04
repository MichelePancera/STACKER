---
title: Input syntax (insert stars, strict syntax)
summary: How STACK inserts implied-multiplication stars and what strict syntax rejects — and the display trap it creates.
covers: [option:insertstars, option:strictsyntax]
source: on-demand/Authoring/Inputs/Input_syntax.md
---

# Input syntax — cheat sheet

Controls how a student's raw text becomes a CAS expression, before any grading.

## Silent-failure gotchas
- **"Insert stars assuming single-character variable names" reinterprets multi-letter tokens as products.** `xe^x` then means \((x\cdot e)^x\), NOT \(x\,e^x\). Known variables/functions are respected (`sin(ax)` stays `sin(a*x)`, not `s*i*n*...`), but this is a frequent surprise. Always show multiplication on-screen (a dot) so the student sees how their input was read at validation.
- **"Insert stars for spaces" turns `sin x` into `sin × x`, which is then rejected as invalid** (can't multiply a function name by its argument). Use space-multiplication with caution.
- **Numerical and units inputs ignore the strict-syntax setting and always use strict** — otherwise scientific forms like `2.23e4` would get stars inserted into them.

## The insert-stars choices
From most to least strict: don't insert (any implied-multiplication pattern like `)(` becomes *invalid*) → insert for implied multiplication only → also for spaces → also assuming single-character names → also assuming no user-functions (so `x(t+1)`→`x*(t+1)` when `x` isn't a defined function). Only a curated subset of the \(2^n\) combinations is offered.

If "don't insert stars", a student *can* type an unknown function `x(t+1)` and it stays valid — forbid that with a bespoke [validator](../../CAS/Validator.md), not with syntax options.
