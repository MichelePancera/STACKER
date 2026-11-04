---
title: Rule-based answer tests (EqualComAss, EqualComAssRules)
summary: Tests of form: equality up to commutativity/associativity, plus opt-in rewrite rules that decide exactly which simplifications count as "the same".
covers: [answertest:EqualComAss, answertest:EqualComAssRules]
source: on-demand/Authoring/Answer_Tests/Rule_based.md
---

# Rule-based answer tests — cheat sheet

Both run with simp off and first require AlgEquiv, so a wrong value always fails.

**EqualComAss** — same expression up to commutativity and associativity of `+`, `*` (with `-`, `/`), `and`, `or`, `=`. `TESTOPTIONS:` none. Use it for: "simplify"/"write in the form…" answers, and form predicates as flags (`lowesttermsp(ans1)`, `scientific_notationp(ans1)` vs `true`), which AlgEquiv would simplify away. Traps:
- No arithmetic, identities or index laws: `x+x`≠`2*x`, `x*x`≠`x^2`, `2/4`≠`1/2`, `3^2`≠`9`, `4.0`≠`4`, `1*x`≠`x`, `x+0`≠`x`, `x^1`≠`x`, `sqrt(x)`≠`x^(1/2)`, `(-x)*(-x)`≠`x^2`, `exp(x)^2`≠`%e^(2*x)`.
- Coefficients and signs: `-1/4*x`≠`-x/4`, `(1/2)*(a+b)`≠`(a+b)/2`, `x/(-y)`≠`-(x/y)`, `(1-x)^2`≠`(x-1)^2`; but `(-x)/y` = `-(x/y)`, `-1+2` = `2-1`, `(a*b)/c` = `a*(b/c)`.
- Floats: `0.75`≠`3/4`; use `num_ensure_rational(ans1)` (converts the whole tree, unlike `rat`).
- Inequalities aren't flipped: `1>x and -3<x`≠`-3<x and x<1`; use `make_less_ineq(ans1)`.
- Sets: `{4,4}`≠`{4}`, `{1,2}` = `{2,1}`, `{1,2}`≠`{1,{2}}`.
- `diff` evaluates, `noundiff`/`'diff` don't: `noundiff(x^2,x)`≠`2*x`.

**EqualComAssRules** — EqualComAss plus the rewrite rules you list, applied anywhere in both trees until nothing changes; then the trees must match. `TESTOPTIONS:` a list of rule names and/or bundles, e.g. `[ID_TRANS,recipMul]`, `delete(zeroMul, ID_TRANS)`. An unknown name, an empty list or an incompatible pair (`intFac`+`intMul`, `negOrd`+`negDist`) → false with an error shown to the student.
Rules: `ID_TRANS` = `zeroAdd` 0+x→x, `zeroMul` 0·x→0, `oneMul` 1·x→x, `oneDiv` x/1→x, `onePow` 1^x→1, `idPow` x^1→x, `zeroPow` 0^x→0, `zPow` x^0→1. `NEG_TRANS`: `negNeg` −(−x)→x, `negDiv` y/(−x)→−y/x, `negOrd` factor out − so the leading coefficient isn't negative. `DIV_TRANS`: `recipMul` x/a·y/b→xy/(ab), `divDiv` a/(b/c)→ac/b, `divCancel`. `INT_ARITH`: `intAdd`, `intMul`, `intPow`. Also `ratAdd` (add integer fractions), `ratLow` (lowest terms), `intFac` (factor integers), `negDist` (distribute unary minus), `sqrtRem` (sqrt→^(1/2)). `noncomAdd`/`noncomMul`/`noncomEq` drop that commutativity; with `noncomMul`, `comMulNum` lets numbers commute, `comNeg` only unary minus. `testdebug` writes both final trees into the answer note.
Use it for: accepting only the trivial rewrites you allow: `1/2*sin(3*x)` = `sin(3*x)/2` with `[oneMul]`, `2/4` = `1/2` with `[ID_TRANS,ratLow]`, `-(x-y)` = `y-x` with `[negOrd]`. Traps:
- No arithmetic unless listed: `2*3`≠`6` without `intMul`.
- Rules are literal, not mathematical: `(2-1)^x`≠`1` (onePow), `x^(2-1)`≠`x` (idPow), `2*2*2`≠`8` (intPow); `3/(-x)`≠`-3/x` under `ID_TRANS` (needs `negDiv`).
- More rules can break a match: `1/2+1/-1` = `-1/2` with `[NEG_TRANS,ratAdd]`, not with `[ID_TRANS,NEG_TRANS,ratAdd]`.
- `oneDiv` removes only a lone `/1`: `x*y/(1*a)` needs `oneMul`. `sqrtRem`: `1/sqrt(3)` = `1/3^(1/2)` but ≠ `3^(-1/2)`.
