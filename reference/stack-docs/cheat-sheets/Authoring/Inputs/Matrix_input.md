---
title: Matrix inputs
summary: Two matrix input types — fixed grid (size inferred from model answer) and variable-size textarea.
covers: [input-type:matrix, input-type:varmatrix]
source: on-demand/Authoring/Inputs/Matrix_input.md
---

# Matrix inputs — cheat sheet

Three ways to take a matrix: **matrix** (fixed grid), **variable size matrix** (textarea), or just let the student type Maxima's `matrix(...)` into an algebraic input.

## Matrix (fixed grid)
- Grid size is **inferred from the model answer** — so the student sees how big the answer must be.
- **Student may not partially fill it.** Empty boxes are filled with `?` and the attempt becomes invalid — STACK cannot cope with blank boxes here.
- **`EMPTYANSWER` cannot be the teacher's answer** (size is read off the model answer). For a genuinely empty correct answer, use a matrix of `null`s: `ta: transpose(matrix([null,null,null]));`
- Bracket shape comes from question-level options, **except matrix inputs cannot display curly `{` brackets.**
- **A matrix of numbers needs a validator**: the input accepts letters in its cells, so a typo is marked and costs the try. Question variables: `validate_numeric(ex) := if listofvars(ex) = [] and freeof(%i, ev(ex, simp)) then "" else "Enter real numbers only: no letters and no i.";`; input `OPTIONS: validator:validate_numeric`. STACK's AI-author rules (`AI_authors/stack_essentials.md`) also ask for a validator, but their example lacks the `%i` part.
- **Why the `%i` part**: `i` is Maxima's constant `%i`, not a variable, so `listofvars` alone lets `i`, `2*i`, `1+i` through. Simplifying first (`ev(ex, simp)`) also catches `sqrt(-4)`. Checked on the local STACK-API, 2026-11-24: `x`, `i`, `2*i`, `1+i`, `sqrt(-4)` are "invalid"; `3`, `-2`, `1/2`, `-7/3`, `sqrt(2)`, `%pi`, and decimals (when floats are allowed) are accepted. Over the complex numbers, drop the `freeof` part and say so in the question.

- **An augmented matrix** (a line before the last columns), as the model answer and in the grid: from STACK 4.14.0 only.

## Matrix of variable size (textarea)
- Student separates elements by **spaces and newlines**.
- Box size sets the starting width.
- With `allowempty`, an empty answer is `EMPTYANSWER` — a *different type* than a matrix (not `matrix()`).
