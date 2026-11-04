---
title: Other answer tests (Sets, Equiv, EquivFirst, PropLogic, Validator)
summary: Set equality with what-is-missing feedback, equivalence-reasoning arguments, propositional logic, and a validator reused as a test.
covers: [answertest:Sets, answertest:Equiv, answertest:EquivFirst, answertest:PropLogic, answertest:Validator]
source: on-demand/Authoring/Answer_Tests/Other.md
---

# Other answer tests — cheat sheet

- **Sets** — equality of two sets. `TESTOPTIONS:` none. SANS and TANS must both be sets `{…}`; anything else is an error (`ATSets_SA_not_set`). Elements are matched after `ev(simp)` + `trigreduce`, and equivalent forms match (`{x^2-1}` = `{(x-1)*(x+1)}`, checked on STACK 4.13); huge powers can fail (`{(x-a)^6000}` ≠ `{(a-x)^6000}`). Feedback: names the student's wrong entries **and the missing ones**, so it gives the answer away (`QUIET: 1` if unwanted); duplicates (`{1,2,1+1}`) still pass but get a duplicates remark. Use it for: a solution set where "what's missing" feedback helps.
- **Equiv** — true iff every step of the student's argument is an equivalence of the previous one. `TESTOPTIONS:` none, or `assumepos`, `assumereal`, `calculus`, or a list of them (`[assumepos]`). SANS: an equivalence-reasoning input (a list of lines). TANS: any list; it is **not compared**, only checked to be a list. Traps:
  - a valid chain to a wrong end, or a single line, passes: check the last line in another node (e.g. on `last(ans1)`).
  - a step that only implies fails (`[x^2=4, x=2]`, but it passes with `assumepos`); a step keeping the same roots passes (`[x^2-6*x+9=0, x=3]`); a comment (string) line makes the test false.

  Feedback: the argument redisplayed with the connectives STACK found.
- **EquivFirst** — Equiv, plus the student's first line must equal TANS's first line up to commutativity and associativity only (`ATEqualComAss`). `TESTOPTIONS:` as Equiv. Traps: an equivalent but rearranged start (`x^2-4=0` for `x^2=4`) fails, and the feedback then shows the expected first line; the last line is not checked either.
- **PropLogic** — logical equivalence of two propositional formulas. `TESTOPTIONS:` none. Takes `and`, `or`, `not`, `implies`, `xor`, `xnor`, `true`, `false` (`not(A) or B` = `A implies B`; `(not A and B) or (not B and A)` = `A xor B`). No feedback. Use it for: "write an equivalent formula"; a flag instead when a particular form is required.
- **Validator** — runs a validator function on SANS: `""` → true; any other string → false, and that string is shown as feedback (unless `QUIET: 1`). `TESTOPTIONS:` the function's bare name, e.g. `validate_nofunctions` — not `[validate_nofunctions]`, not applied. TANS: anything non-empty, ignored (e.g. `null`). Traps: a name that isn't a defined function (`validate_nodef`), or one that doesn't return a string (`first`), fails with an error note. Example: `validate_nofunctions` fails `f(x)`, passes `x^2+sin(1)`.
