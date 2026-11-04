---
title: Calculus answer tests (Diff, Int, Antidiff, AddConst)
summary: Grading differentiation and indefinite-integration answers, including the constant-of-integration and log-absolute-value traps.
covers: [answertest:Diff, answertest:Int, answertest:Antidiff, answertest:AddConst]
source: on-demand/Authoring/Answer_Tests/Calculus.md
---

# Calculus answer tests — cheat sheet

- **Diff** — passes iff SANS is algebraically equivalent to TANS (form not checked); if SANS differentiates to the integral of TANS, feedback says the student seems to have integrated. `TESTOPTIONS:` the variable. Use it for: derivative answers, for that feedback. Traps: with `e^x` the feedback fires on e.g. `e^x+2`; set `QUIET: 1` there.
- **Int** — SANS and TANS are antiderivatives of the same function, and SANS has a constant of integration. `TESTOPTIONS:` the variable, or a list `[x, opt, ...]` (at most 4 entries) with `NOCONST`, `FORMAL` and/or the integrand. TANS: with or without `+c`, any letter.
  - Constant: `+c` in any letter, linear forms too (`-c`, `3*c`, `(x^3+c)/3`, `+c+1`). Missing, numeric (`+1`) or weird (`+c^2`, `+c+k`) fails; `NOCONST` condones missing or numeric, not weird.
  - Logs: STACK sets `logabs:true` (`integrate` gives `log(abs(x))`). If TANS has `abs` in its logs, SANS must too (`ln(x)+c` fails); if not, either passes. With several logs, SANS must use `abs` in all or none. `log(abs(x^2-9))+c` fails against `log(abs(x-3))+log(abs(x+3))`; `log(abs((x-3)*(x+3)))+c` passes.
  - `FORMAL` accepts a SANS whose derivative matches, so also a missing constant: `ln(abs(x+3))/2` against `ln(abs(2*x+6))/2+c`. KNOWN WRONG: `NOCONST` alone fails that pair.
  - Traps: a difference containing any letter other than the variable counts as the constant: `ln(k*x)` and `atan((a*x+1)/(a-x))` (vs `atan(x)`) pass with no `+c`. KNOWN WRONG: `(x^(k+1)-1)/(k+1)` passes with no `+c`, and `(x^(k+1)-1)/(k+1)+c` fails as a weird constant. The integrand option only changes what the generic feedback displays; marking compares derivatives.
  - Feedback: specific for a missing, numeric or weird constant, missing or inconsistent `abs`, and differentiating instead; otherwise it shows the integrand and the derivative of SANS. A weird constant, inconsistent `abs` and a match only by formal derivative add "Please ask your teacher about this."
  - If it misbehaves, use Antidiff + AddConst.
- **Antidiff** — only checks that SANS and TANS have algebraically equivalent derivatives. `TESTOPTIONS:` the variable alone (not a list). Traps: no constant needed and any accepted (`x^3/3`, `+c^2`, `+c+k`); `abs` in logs and the form are ignored. KNOWN WRONG: `log(x)^2-2*log(c)*log(x)+k` fails against `ln(abs(c/x))^2`. Feedback: "differentiated instead" (not for `e^x`), else the integrand and SANS's derivative.
- **AddConst** — SANS has exactly one letter beyond those in the options, entering as an additive constant. `TESTOPTIONS:` the variable, or a list of the letters to ignore (integration variable and every parameter), e.g. `[x, n]`; add `NONSTRICT` anywhere in the list to accept any term in that letter alone. TANS: ignored. Traps: the rest of SANS is not checked (`4*x*cos(x^12/%pi)+c` passes), so put Antidiff first: together they establish the indefinite integral. Strict means the derivative by the constant is 1: `-c`, `3*c`, `(x^3+c)/3`, `ln(k*x)` fail; `+c+1`, `ln(x*exp(c))` pass. `NONSTRICT` passes `+c^3`, `ln(k*abs(x))`, not `x^3/3*c`. An unlisted parameter (`x^(k+1)/(k+1)+c` with option `x`) or a typo like `X` fails as several constants. Gives its own feedback.
