---
title: Multiline inputs (Text area / Equivalence)
summary: Inputs whose answer is a LIST of expressions, one per line — teacher answer and syntax hint must also be lists.
covers: [input-type:textarea, input-type:equiv]
source: on-demand/Authoring/Inputs/Multiline_input.md
---

# Multiline inputs — cheat sheet

Two input types take multiple lines, each line a valid algebraic expression; the result in Maxima is a **list**, one element per line. Text area is the general one; [Equivalence reasoning](../../Specialist_tools/Equivalence_reasoning/index.md) is the line-by-line reasoning variant.

## Silent-failure gotchas
- **The teacher's answer AND any syntax hint must themselves be lists** of valid Maxima expressions. Passing a bare expression instead "may result in strange behaviour" (no clean error).
- With `allowempty`, an empty answer is `[EMPTYANSWER]` (a list, never a bare atom) so the student answer's type stays a list — your PRT can rely on always getting a list.
- A syntax hint is processed as castext, then re-read as a Maxima list; noun operators are stripped for display (`nounand`→`and`). So a hint like `[2x+x=?]` displays literally even though its contents aren't valid Maxima.

Because the answer is a list of arbitrary length, a text area is the idiomatic way to let a student give *as many* expressions as they choose — better than combining several inputs some of which are left empty.
