---
title: Multiple-choice inputs (checkbox / radio / dropdown)
summary: The [[value,correct,display]] model-answer format, noun forms, shuffle-and-question-note, partial marking, and the type-mismatch traps.
covers: [input-type:checkbox, input-type:radio, input-type:dropdown,
         maxima:mcq_correct, maxima:mcq_incorrect, maxima:multiselqn, maxima:multiselqnalpha]
source: on-demand/Authoring/Inputs/Multiple_choice_input.md
---

# Multiple-choice inputs — cheat sheet

Each option is a CAS expression (not castext). Checkbox returns a **list** of selected values; radio and dropdown return a **single** value. The PRT assesses that value as normal — MCQ inputs have no per-option feedback field.

## Model answer format
The "model answer" field carries ALL options, not just the correct one — a list of lists `[[value, correct, display], ...]`:
- `value` — the CAS expression returned as the student's answer.
- `correct` — `true`/`false` (anything not `true` is treated as `false`); at least one must be `true`.
- `display` (optional) — what the student sees instead of `value`; used only when building the question. LaTeX display strings must double every backslash (`"\\( \\sin(x) \\)"`).

```
ta:[[diff(p,x),true],[p,false],[int(p,x),false]];
```
Helpers: `mcq_correct(ta)` / `mcq_incorrect(ta)` return the true / false values. `multiselqn`, `multiselqndisplay`, `multiselqnalpha(corbase,numcor,wrongbase,numwrong)` build randomised arrays.

## Silent-failure gotchas
- **Use noun forms for `value`** where one exists: `nounor` not `or` (bare `or` simplifies — `x=1 or x=2` collapses to `false`); `'diff`/`'int` not `diff`/`int` (which evaluate away the displayed operation); `%union` not `union`. STACK matches the student's selection as if typed into an algebraic input, where functions become nouns.
- **Switching an input between radio/dropdown and checkbox breaks the PRT** — single value vs list is a type mismatch. `mcq_correct` returns a *list*, so for radio/dropdown you often need its `first`.
- **If you shuffle the options you MUST put the order in the question note** (e.g. `{@maplist(first,ta)@}`) — variants are "the same" iff their question note matches, so an unshuffled note makes all variants collide.

## Options that hold on every variant
- **The right option must not always sit in the same place**, or students learn the place. Shuffle in the question variables, `ta: random_permutation(ta);` (then the order goes in the question note, above), or vary which option is right across variants.
- **Each `value` is a fixed key, not a position**: an atom naming the option (`rowreduce`, `freevar`), with the wording in `display`. The PRT, feedback and qtests name the key, so they stay right after a shuffle and on every variant. A position number (1, 2, 3) no longer matches what was shown once shuffled, and STACK says its validation line then confuses. Values must be distinct: STACK throws an error on a duplicate.
- **Check that every distractor is false on every variant.** Random parameters can make a "wrong" option true, or equal to the right one. One qtest per distractor, expecting the false branch, runs on every deployed seed and catches it.
- **Dropdowns cannot render LaTeX** (HTML/MathJax limitation) — use HTML entities in the string (`"&ge;"`, `"&#8484;"`) instead.
- Checkbox "none selected" is indistinguishable from "not answered" — add an explicit "none of these" option (e.g. value `null`); never rely on an empty checkbox.
- Radio/dropdown auto-prepend a "Not answered" option so a choice can be retracted; remove with extra option `nonotanswered` (not recommended).

## Recommended settings
Turn **Show validation = No** (and must-verify off): the "your answer was interpreted as..." line is confusing when `value` differs from `display` (e.g. an integer key behind a worded choice), and adds nothing for a click-choice. This is the standard post-authoring MCQ tidy.

## Partial marking
Set the PRT Score to a Maxima value in [0,1] rather than one node per partial case, e.g. in feedback variables:
```
incorrectInputs: sublist(ans1, lambda([x], member(x, mcq_incorrect(MCQ))));
mark: if emptyp(incorrectInputs) then length(ans1)/length(mcq_correct(MCQ)) else 0;
```

## Test cases
In a qtest, type the expected **`value`** (never the `display`). A blank test result usually means the value doesn't match a real option.
