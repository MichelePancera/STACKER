---
title: Grading recipes — which answer test, or which flag
summary: How this pipeline chooses a node's check: STACK's own answer test when one does exactly the check (with its TESTOPTIONS), a Maxima flag graded by AlgEquiv for follow-through, properties and combined checks. One table row per kind of check, with the test and the ready-to-paste flag. Distilled from STACK's own answer-test source.
covers: [concept:grading, answertest:AlgEquiv, answertest:NumDecPlaces, answertest:NumAbsolute,
         answertest:NumRelative, answertest:NumSigFigs, answertest:FacForm, answertest:Int,
         answertest:AddConst, answertest:Sets, maxima:decimalplaces/significantfigures/algebraic_equivalence,
         concept:follow-through]
source: distilled from moodle-qtype_stack/stack/maxima/assessment.mac
---

# Grading recipes — cheat sheet

**Choose the check per node.** When one STACK answer test does exactly the check,
use it: `TEST: <Name>`, `TESTOPTIONS: <its option>` when it takes one, `SANS:
<input>`, `TANS: <teacher answer>`. It reads as a normal STACK question in Moodle
and gives its own feedback (`QUIET: 1` hides it). Each test's options and traps
are on its family sheet (`Answer_Tests/<Family>.md`); STACK's own cases for one
test are on demand at `stack-docs/Authoring/Answer_Tests/Cases/<Name>.md`.

**Use a flag instead** for follow-through, a *property* (non-zero, parallel,
one of several forms), or several checks combined: Maxima in the PRT's
`FEEDBACKVARIABLES` ending in a true/false flag, node `SANS: <flag>`, `TANS:
true` (TEST stays AlgEquiv). A plain exact check needs neither: `SANS: <input>`,
`TANS: <teacher>`. Below, `ans1`/`ta1` are the input / teacher answer; `tol`,
`d`, `n` whatever the question set. **Numbers the student types into cells and
graded by a property** (non-zero, parallel, rank): `CAS/Genuine_numbers_and_zero.md` first.

| Check | Answer test | Flag, when you need one | Watch |
|---|---|---|---|
| Typed with exactly d decimal places | `NumDecPlaces`, `TESTOPTIONS: d` | — (a flag can't see trailing zeros) | SANS must be the bare input |
| Value rounded to d places, any typed form | — | `is(equal(round(ans1*10^d)/10^d, round(ta1*10^d)/10^d))` | **never `dispdp`** (display object, hangs the CAS) |
| Within tolerance (absolute / relative) | `NumAbsolute` / `NumRelative`, `TESTOPTIONS: tol` | `is(abs(ans1-ta1) < tol)` / `is(abs(ans1-ta1) <= tol*abs(ta1))` | — |
| To n significant figures | `NumSigFigs`, `TESTOPTIONS: n` | `is(equal(significantfigures(ans1,n), significantfigures(ta1,n)))` | `significantfigures`, **not `dispsf`** |
| Factored / partial fractions / completed square | `FacForm` / `PartFrac` / `CompSquare`, `TESTOPTIONS: x` | — | see `Form.md` |
| Antiderivative up to a constant | `Int`, `TESTOPTIONS: x` | `is(equal(ratsimp(diff(ans1,x) - f_expr), 0))` | differentiate the answer; don't compare it |
| Unordered collection | `Sets` (a set answer) | `is(setify(listify(ans1)) = setify(listify(ta1)))` | bare `setify` ERRORS on a `{…}` answer: `listify` first. No `setequal` in Maxima. Both match elements by **form**: with radicals (vectors, bases, eigenvalues) a correct `sqrt(6)/6` misses `1/sqrt(6)`; for numbers, flag by value with the numcheck block, both ways: `every(lambda([a], some(lambda([b], equal_p(a,b)), ta1)), ans1) and every(lambda([b], some(lambda([a], equal_p(a,b)), ans1)), ta1)` (lists; `listify` a set); a set of vectors: test the property by value (span with `exact_rank`, `B . ans` a permutation matrix), never `setify` of columns |
| One of several correct forms | — | `is(some(lambda([g], algebraic_equivalence(ans1,g)), [g1,g2,g3]))` | qtest one input per accepted form |
| Scalar multiple / same direction | — | `is(all_real_p(ans1) and not zero_vector_p(ans1) and parallel_p(ans1, ta1))` | the numcheck block; **not `rank(addcol(...))`**, which `inf` and disguised zeros fool |
| Follow-through (part 2 vs part 1) | the test, with `ans1` as TANS | `ans1` where you'd use the teacher value | a later PRT can read an earlier input by name |

`algebraic_equivalence(a,b)` is the Maxima behind `AlgEquiv` (`simplify(a-b)=0`).
Strings, regular expressions, Levenshtein, units and Parsons have no flag
equivalent: use the test (`String.md`, `Units.md`, `Drag_and_drop/Parsons.md`).
