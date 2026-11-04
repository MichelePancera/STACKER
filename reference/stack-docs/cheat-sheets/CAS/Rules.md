---
title: Rules, patterns & buggy rules
summary: Maxima's let/letsimp pattern rewriting (with STACK's block workaround) and STACK's buggy-rule functions for detecting specific errors.
covers: [maxima:let, maxima:letsimp, maxima:buggy_pow, maxima:mediant, maxima:matchdeclare]
source: on-demand/CAS/Rules.md + on-demand/CAS/Buggy_rules.md
---

# Rules, patterns & buggy rules — cheat sheet

## Pattern rewriting (`let` / `letsimp`)
`matchdeclare` + `let` define a rewrite rule; `letsimp` applies it. **Only partial support (since v4.8.0)** — `let`'s `->` operator breaks the Maxima-PHP connection, so **you MUST wrap `let` inside a block returning a parseable last value**:
```
matchdeclare([a],true);
p1:(let(sin(a)^2, 1-cos(a)^2), letsimp(sin(x)^4));   /* → cos^4(x)-2cos^2(x)+1 */
```
The bare desktop form (`let(...)` then `letsimp(...)` on separate lines) will NOT work in STACK. Matrix example — make `I` act as the identity:
```
orderless(I); matchdeclare([a],true);
(let(I*a, a), let(I^2, I), true);   /* block returns true so PHP can parse it */
p:letsimp(expand((A+I)^3));
```

## Buggy rules (detect a specific WRONG answer)
Apply a deliberately wrong rule so you can compare the student's answer to the mistaken result:
- **`buggy_pow(ex)`** — the buggy linearity rule \((a+b)^n \to a^n+b^n\).
- **`mediant(ex1,ex2)`** — naive fraction addition \(\frac{p_1}{q_1}\oplus\frac{p_2}{q_2}=\frac{p_1+p_2}{q_1+q_2}\) (a real construct for Farey sequences, but handy for catching the classic add-numerators-and-denominators error). `num`/`denom` treat a non-fraction as "over one".
