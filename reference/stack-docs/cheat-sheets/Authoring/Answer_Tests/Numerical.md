---
title: Numerical answer tests (tolerance, sig figs, decimal places)
summary: Tolerance, comparison, significant-figure and decimal-place tests, their TESTOPTIONS and traps; SAns must be the bare input name.
covers: [answertest:NumRelative, answertest:NumAbsolute, answertest:GT, answertest:GTE,
         answertest:NumSigFigs, answertest:SigFigsStrict, answertest:NumDecPlaces, answertest:NumDecPlacesWrong]
source: on-demand/Authoring/Answer_Tests/Numerical.md
---

# Numerical answer tests

**SAns must be exactly the input name** (`ans1`), never an expression of it: NumSigFigs, SigFigsStrict and NumDecPlaces count the digits as typed, and the CAS adds/drops trailing zeros. TANS may be exact (`pi`, `1/7`) except in NumDecPlacesWrong, and its trailing zeros are never checked. TESTOPTIONS is evaluated by the CAS, so a question variable works. Feedback: NumSigFigs and NumDecPlaces print their own (wrong digits/places, inaccurate, wrong sign) unless `QUIET: 1`; SigFigsStrict, GT, GTE print none. Follow-through, properties and combined checks: a flag instead ([Grading_recipes](Grading_recipes.md)). Wrong order of magnitude only: flag `integerp(rat(float(log(sa/ta)/log(10))))`.

- **NumRelative** — `abs(sa-ta) <= opt*abs(ta)`. **NumAbsolute** — `abs(sa-ta) < opt` (strict). `TESTOPTIONS:` the tolerance, e.g. `0.01`. TANS: a number, list (order matters) or set (order ignored); the student must give the same kind and length. Traps: both sides are floated, so an exact student entry (`sqrt(2)`) passes like a decimal; non-numbers fail (`x=1.5`, `inf`, `0.99*%i`); NumRelative with `ta=0` passes only an exact 0.
- **GT / GTE** — student `>` / `>=` TANS. `TESTOPTIONS:` none. Use it for: "give a number above ta". Traps: decided on `float(sa-ta)`, so sharp comparisons can round wrongly; `inf` or a non-number fails; exact forms are fine (`pi+2 > 5`).
- **NumSigFigs** — written to `n` sig figs (liberally counted) AND accurate. `TESTOPTIONS:` `n`; `[n,m]` written to n sf, value correct to m sf (`[n,n-1]` forgives the last digit; `[4,3]` takes 3.143 for pi); `[n,0]` count only, TANS ignored; `[n,-1]` at least n sf, and the answer rounded to n sf must match (8.250434 passes for 8.250 with `[4,-1]`, 8.25 fails). Integers only. Traps:
  - Liberal count: `100` is 1–3 sf (passes "1000 ~ 999" at 2), but `1E3` is 1 sf; too many fails (`10.0` for 2 sf, `1.500` for 3); `0`, `0.0` are 1 sf, `0.00` is 2.
  - TANS is rounded to n sf first; accuracy is ±0.5 of the last place, so `9.8` passes as 10 to 2 sf, `9.5` fails; `180` for 178.35 at 3 sf fails as inaccurate.
  - The student must type a decimal number (`pi` fails, NotDecimal). Sign must match. `1.23e-3`, `138*10^-3` are fine.
- **SigFigsStrict** — surface sig-fig count only, value NOT checked. `TESTOPTIONS:` integer n. TANS: ignored (anything). Strict rules: `100` 1 sf, `100.` 3, `1.00e2` 3, `0.0010` 2, `0`/`0.0`/`.0` 1, `0.00` 2; `15.10` is not 3. Units are ignored (`9.81*m/s^2` has 3). Pair with a NumAbsolute/NumRelative node for the value, or use NumSigFigs.
- **NumDecPlaces** — written to exactly n decimal places AND equal once both are rounded to n places. `TESTOPTIONS:` positive integer n. Traps: trailing zeros required (`7.000` fails at 4 dp, `7.0000` passes); the student must type a float (`pi`, an integer: invalid); TANS may be exact (`3.1416 ~ pi` at 4).
- **NumDecPlacesWrong** — same first n significant digits, decimal point anywhere (`3.141 ~ 31.41`). `TESTOPTIONS:` positive integer n (digits compared). Use it for: feedback on a misplaced point, after a correctness node failed (it also passes the correct answer). Traps: digits are truncated, not rounded (`0.1230 ~ 1239` passes at 3); trailing zeros condoned; both must be plain numbers (student `pi` rejected; give TANS as `float(...)`); a student `0` passes against any positive TANS (`0 ~ 5` at 3 is correct: STACK bug, checked on 4.13), so put a correctness node first.
