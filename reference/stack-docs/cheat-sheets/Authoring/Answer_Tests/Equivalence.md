---
title: Equivalence answer tests (AlgEquiv & friends)
summary: AlgEquiv per object type and its false negatives, plus AlgEquivNouns, CasEqual, SubstEquiv, SysEquiv and SameType, with each test's options and traps.
covers: [answertest:AlgEquiv, answertest:AlgEquivNouns, answertest:CasEqual,
         answertest:SubstEquiv, answertest:SysEquiv, answertest:SameType]
source: on-demand/Authoring/Answer_Tests/Equivalence.md
---

# Equivalence answer tests — cheat sheet

Strict → loose: CasEqual, EqualComAss(Rules) ([Rule_based](Rule_based.md)), AlgEquivNouns, AlgEquiv, SubstEquiv. "KNOWN WRONG" = STACK's own cases mark these different although they are equal.

**AlgEquiv** — mathematically equal; always simplifies fully and evaluates nouns, whatever the question's simp. `TESTOPTIONS:` none. Use it for: expressions, lists, sets, matrices, equations, inequalities, real sets (`oo`, `cc`, `%union`), `f(x):=...`, strings (case-sensitive), and flags (`predicate(ans1)` vs `true`); a form predicate (`scientific_notationp`, `lowesttermsp`) needs simp off, so test it with EqualComAss. Traps:
- Wrong type for TANS (expression vs equation, `co(1,2)` vs `1<=x nounand x<2`) → false, with feedback naming the expected type.
- Floats: `0.5`=`1/2` but `0.33`≠`1/3`, `452`≠`4.52*10^2`, `100.4-80.0`≠`20.4`: use [Numerical](Numerical.md).
- Equations: same roots with multiplicity, never solved, `assume` drops no root: `(x-2)^2=0`≠`x=2`, `a*x=a*y`≠`x=y` (TANS `a=0 or x=y`), `x=sqrt(a)`≠`x^2=a`, `abs(x)=abs(y)`≠`x=y`; `x^2=4` = `x=2 or x=-2`. TANS `all`/`none` for every x / no solution.
- Inequalities: compared as solution sets, variable name ignored (`a>1` = `x>1`). KNOWN WRONG: `abs(x)<2` vs `-2<x and x<2`, `abs(x)>1` vs `x<-1 or x>1`, `x^2<=9` vs `abs(x)<=3`.
- Sets: canonical form, no radcan: `{-sqrt(2)/sqrt(3)}`≠`{-2/sqrt(6)}`, `{(2-2^(5/2))/2}`≠`{1-2^(3/2)}`, KNOWN WRONG `{5/4*%e^(%i*%pi/6)}` vs `{5*sqrt(3)/8+5/8*%i}`. Simplifying both sides doesn't fix it: `ratsimp` (even with `algebraic:true`) misses `{sqrt(2/3)}` vs `{sqrt(6)/3}`, `radcan` misses `{1/(1+sqrt(2))}` vs `{sqrt(2)-1}` (STACK-API, 2026-11-27). Match elements by value: `radcan(a-b)=0`, or the numcheck `equal_p` (nested radicals); see Grading_recipes, "Unordered collection".
- Lists and sets: wrong length/size or entries → feedback showing which of the student's entries are wrong (`QUIET: 1` hides it). Inequalities: feedback on wrong strictness/direction.
- Not equal: `(a^b)^c`≠`a^(b*c)` (equal with `assume(a>0)`), `x`≠`sqrt(x^2)`, `sqrt((x-3)*(x-5))`≠`sqrt(x-3)*sqrt(x-5)`, `log(abs(x^2-9))`≠`log(abs(x-3))+log(abs(x+3))`. KNOWN WRONG: `abs(x^2-4)` vs `abs(x-2)*abs(x+2)`, `(sqrt(108)+10)^(1/3)-(sqrt(108)-10)^(1/3)` vs `2` and other nested surds, `atan(1/2)` vs `%pi/2-atan(2)`, `asinh(x)` vs `ln(x+sqrt(x^2+1))`, integrals differing only in the dummy variable.
- `X`≠`x`; `x1`, `x_1`, `x[1]` all differ; `-inf`≠`minf`, `2*inf`≠`inf`. `diff(y,x)` is 0 (write `y(x)`). Units are ignored: `9.81*m/s^2` = `stackunits(9.81,m/s^2)`.
- Timeout on big powers: in the PRT's feedback variables set `algebraic_equivalence_factorp:false;` and/or `algebraic_equivalence_trigexpandp:false;` (weaker test).

**AlgEquivNouns** — AlgEquiv, but noun forms stay unevaluated. `TESTOPTIONS:` none. Use it for: an unevaluated derivative/integral (`'diff(y,x)`, `noundiff(y,x)`, `'int`, `nounint`). Traps: verbs still evaluate, so `'diff(y,x)`≠`0` while `diff(y,x)`=`0`, and `y(t)='int(s^2,s,0,t)`≠`y(t)=t^3/3`; `noundiff(y,x)`≠`noundiff(y(x),x)`; logic nouns (`nounand`) ARE evaluated: use EqualComAss.

**CasEqual** — identical parse trees, simp off. `TESTOPTIONS:` none. Use it for: almost nothing; prefer EqualComAss(Rules) or a predicate flag. Traps: no commutativity or associativity: `x+x^2`≠`x^2+x`, `a+(b+c)`≠`a+b+c`, `2^2`≠`4`, `x^(1/2)`≠`sqrt(x)` (wrap both in `ev(...,simp)` to compare simplified forms); predicates run unsimplified: `integerp(-1)` is false (use `integerp(ev(-1,simp))`).

**SubstEquiv** — AlgEquiv up to renaming variables (`x^2+y` = `a^2+b`, `X^2+1` = `x^2+1`). `TESTOPTIONS:` optional list of variables never renamed, e.g. `[t]`; not a list → false with an error shown to the student. Use it for: arbitrary constants (`A*cos(t)+B*sin(t)` vs `P*cos(t)+Q*sin(t)`, options `[t]`). Traps: at most 4 variables; with `[x]` fixed, a student who used `t` for `x` is wrong; a match by renaming shows the student the substitution found (`QUIET: 1` hides it).

**SysEquiv** — two lists of polynomial equations have the same solutions (Gröbner bases). `TESTOPTIONS:` none. TANS: a list of equations. Use it for: "set up / solve the system" when any equivalent system counts. Traps: needs no solving: `[x^2=1]` = `[(x-1)*(x+1)=0]`; a list of only `var=num` is checked against the full solution, so `[x=1]`≠`[(x-1)*(x+1)=0]`; variables must match TANS's (an extra `d=90` fails: `SANS: stack_eval_assignments(ans1)` removes such assignments); non-polynomial equations are rejected. Feedback: under/overdetermined (wrong equations highlighted), extra/missing/wrong variables.

**SameType** — same kind of object (expression, list, set, matrix, equation, inequality…), recursing into list and matrix entries; values, lengths and sizes ignored. `TESTOPTIONS:` none. Use it for: checking the answer's shape before its value. Traps: inequalities and their `and`/`or` combinations are one type (`x>1 and x<3` ~ `x>=1`); `[[1,2],[2,3]]`≠`matrix([1,2],[2,3])`. No feedback.
