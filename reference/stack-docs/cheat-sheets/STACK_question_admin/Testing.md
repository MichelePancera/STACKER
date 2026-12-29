---
title: Question tests (qtests)
summary: Unit tests for a question — inputs → expected score/penalty/answer notes; the RAW:/CT: prefixes, answer-note matching, and simp:false test construction.
covers: [concept:testing, maxima:s_assert, maxima:mcq_correct, answernote]
source: on-demand/STACK_question_admin/Testing.md
---

# Question tests (qtests) — cheat sheet

Automated unit tests: STACK assigns values to the inputs and checks the resulting **score, penalty, and answer notes** against your expectations. **Every question should have at least a teacher-answer test (expects full marks) and one wrong-answer test** (proves the PRT doesn't award marks to everything). A failing test is a mismatch, not always a question bug.

## Each test specifies
1. a value per input (may use question variables → reflects random variants), 2. expected score + penalty (**floats, not `2/3`; rounded to 3 dp**; blank penalty = question default; **`-1` = ignore this field** — discouraged, and v4.13+ only), 3. expected **answer notes** per PRT.

## Input-value prefixes
- **`RAW:2 x`** — use the remainder as a literal string, NOT evaluated, question variables NOT substituted at construction (but the PRT still sees them later). For testing **invalid** input, or forcing a value that's also a variable name (`RAW:n`).
- **`CT:{#a#}{#v#}`** — evaluate the remainder as castext to build the input string (test insert-stars etc.). Use `{#...#}` (Maxima), never `{@...@}` (LaTeX).

## Answer-note expectations
Separate expected notes with `|`. **The test passes iff the PRT produces all expected notes in order — extra notes are condoned.** Specials: `()` = any note here; `NULL` = PRT didn't fire (invalid input); `prt1-bail` = tree bailed out in feedback variables (don't anchor it). **Anchoring**: `[...]` both ends fixed, `(...]` last note fixed (the default), `[...)` first fixed, `(...)` neither. Answer-test-generated notes depend on input and are omitted from auto-built expectations (add manually if wanted).
- **Never leave the expected note empty**: from STACK 4.15.0 the test fails with "Expected result is empty".
- (Legacy < v4.13.0: only the *last* note was compared. Old questions keep that behaviour.)
- **Our servers (checked 2026-10-14; Edinburgh again 2026-11-10):** IDEMS's (the app's default) and Trieste are pre-4.13, Edinburgh is 4.14. So write **one note, where the tree ends**: a route or `-1` passes on Edinburgh and fails on the others. `NULL` works on all of them, with the expected score and penalty **left blank** (a score of 0 fails).

## Test construction is always simp:false
- Test inputs are **never simplified**, regardless of question options (so you can test that a student typed the *value* `a+b`, not `ev(a+b,simp)` — often you need both tests). Wrap in `ev(...,simp)` to simplify a constructed input. `'` (apostrophe) prevents evaluation of things like `limit` that fire even under simp:false.
- A test input is parsed as **STUDENT** input: question-variable *values* are substituted, but a **function defined in the question variables cannot be called** from it — `cols_to_set(ta_alt)` comes back *invalid* ("missing `*`", forbidden function `set`, forbidden variables `cols`/`alt`), so every test silently fails on every seed. Build each test answer as a **named question variable** (`ta_alt_s: cols_to_set(ta_alt);`) and put the name in the test. (Verified on the local STACK-API, 2026-09-05, U09.08 of the linear-algebra bank.)
- Always use `.` as decimal separator (strict Maxima). Matrix/textarea/equiv test cases must be full Maxima statements (`matrix([1,2],[2,3])`, or a list).

## Per-type notes
- **MCQ**: the test value must be a real option or you get a runtime error — build it with `first(mcq_correct(ta))` (radio/dropdown) or `mcq_correct(ta)` (checkbox), NOT the raw teacher-answer list.
- **Numerical sig-figs/dp**: use `dispdp(x,n)` (or `dispsf(x,n)`) to construct a value with trailing zeros, in the recipe itself or through a question variable (`ta_s: dispdp(ta,2)`). Checked on STACK 4.13, 2026-10-21.

## s_assert (guard question variants)
`s_assert(ex1, ex2)` throws if `is(ex1=ex2)` isn't true. In **question variables** it stops a bad variant being served (e.g. `s_assert(is(n=0), false)` blocks the `n=0` variant); appears in bulk testing. In **feedback variables** runtime errors are ignored (guard-clause use). Question variables must be runtime-error-free or all tests fail.
