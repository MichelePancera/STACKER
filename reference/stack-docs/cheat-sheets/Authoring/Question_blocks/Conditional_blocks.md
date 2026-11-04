---
title: Conditional & loop blocks (if / foreach / define)
summary: [[if]]/[[elif]]/[[else]], [[foreach]] iteration, and [[define]] — plus the predicate-evaluation trap in if tests.
covers: [block:if, block:foreach, block:define]
source: on-demand/Authoring/Question_blocks/Conditional_blocks.md
---

# Conditional & loop blocks — cheat sheet

## `[[if]]` / `[[elif]]` / `[[else]]`
```
[[ if test='oddp(var)' ]] odd
[[ elif test='is(var=0)' ]] zero
[[ else ]] even
[[/ if]]
```
`test` must be a Maxima expression evaluating to **`true`/`false`**.
- **Silent trap: Maxima doesn't always reduce a predicate to true/false.** `test="p<1"` can stay *unevaluated*, so the true branch silently isn't taken. Force it: `test="is(p<1)"` or `test="ev(p<1,simp,pred)"`. (Since 4.4 this matches Maxima if-else, but the problem returns if simplification is off.) It's the author's job to ensure every test resolves.

## `[[foreach]]`
Iterates over lists/sets, redefining variables each pass; `{#x#}` prints the current value.
```
[[ foreach x="[1,2,3]" y="makelist(x^2,x,4)" ]] ({#x#},{#y#}) [[/ foreach ]]
```
Multiple variables iterate in sync; iteration stops with the shortest. (Since 4.4 there's no extra CAS-evaluation cost per nesting level.)

## `[[define]]`
Changes a CAS variable mid-CASText; left-to-right within one block:
```
[[ define a='1' b='a+1' c='a+b' /]] {#a#}, {#b#}, {#c#}  → 1, 2, 3
```
Not recommended for routine use (hurts readability; unlike question variables it's scoped to that CASText only) — but that scoping is occasionally useful.

## Implode idiom (sum with unknown number of terms)
Combine `foreach`+`define`+`if` with a `_first` flag to place separators (Maxima's `simplode(L," + ")` does the string version). Build such sums *without simplification* and let STACK's display decide when `a+(-b)` shows as `a-b` — otherwise unary minus renders as literal `+ {-b}`.
