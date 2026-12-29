---
title: Bespoke validators & feedback
summary: Author-defined input validation — a single-arg function returning "" (valid) or an error string; combining, reusing, and localising them.
covers: [option:validator, option:feedback, maxima:stack_multi_validator, maxima:stack_seq_validator]
source: on-demand/CAS/Validator.md
---

# Bespoke validators & feedback — cheat sheet

The input extra option `validator:fn` runs an author function to add validation (can make an answer invalid); `feedback:fn` adds a message without changing validity. Check the [built-in input options](../Authoring/Inputs/Input_options.md) before writing your own.

## The contract
A validator is a **pure function of ONE argument** (the student answer):
- returns **`""` or `true`** → valid.
- returns a **non-empty string** → invalid, and that string is shown as the validation error. (The empty-string-for-valid convention exists to push you to write real error messages.)
```
validate_listlength(ex) := block([l],
  if not(listp(ex)) then return(castext("Your answer must be a list")),
  l:length(ex),
  if l < 3 then return(castext("Your list only has {#l#} elements, too few.")),
  "");
```
Then in the input's extra options: `validator:validate_listlength`.

## Rules that bite
1. **No reference to the input name** inside the function (you can't reference an input in the question variables at all).
2. Runs **always with `simp:false`**, regardless of question settings.
   **So do the question variables:** with a validator (or `feedback:`) on an input, STACK runs them again with `simp:false` each time it checks an answer. A redraw loop whose condition needs simplified numbers, e.g. `while mod(B^2+k^2,4*A)#0 do ...`, never ends there and every test fails with STACK's generic error or a timeout. Write the condition as `is(ev(mod(B^2+k^2,4*A),simp)#0)`, or build the values without a loop.
3. Runs **after** built-in validation and only if otherwise valid — so you can assume Maxima can already evaluate the expression (no missing `*`, no mismatched brackets). You **cannot** replace core validation.
4. The student still can't use any question-variable name.
5. One input only — no cross-input validation.
6. Naming convention: start with `validate_` / `feedback_`, **lower case only**: before STACK 4.13.1 `validator:validate_C` calls `validate_c`, which doesn't exist, and every answer is invalid (checked on 4.13.0, 2026-12-29).
7. Only the function's name goes in the option: `validator:f(x1)`, with arguments, comes with STACK 4.16.

## Combining
Write one function per property, then combine:
- `stack_multi_validator(ex, [f1,f2,...])` — runs ALL, concatenates messages.
- `stack_seq_validator(ex, [f1,f2,...])` — runs in order until one fails (so later ones may assume the earlier form).
- If any validator throws (e.g. `any_listp` on a non-list), the answer is invalid.

## Reuse & localisation
- A validator can be reused across inputs, and as an answer test — see [ATValidator](../Authoring/Answer_Tests/Other.md).
- Localise messages with the `[[lang]]` block, or draw from the language pack via `[[commonstring key='...' /]]` (inject variables with `m0='X'` / `raw_m0='X'`).
- Share via `stack_include("contribl://validators.mac")` (external validators named `validator_...`); supported ones live in `stack/maxima/validator.mac`.

## Timeout note
Bespoke validators can trigger *unrelated* Maxima timeouts when question variables use `limit`/`integrate` (Maxima's "interactive mode"). Workaround: force-evaluate those, e.g. `c: ev(int(e^(s*x),x,0,1), simp);`.
