---
title: Units answer tests (dimensional quantities)
summary: The six Units tests (sig figs, absolute, relative; converting or strict), their TESTOPTIONS and traps, plus the units input in one line.
covers: [answertest:Units, answertest:UnitsStrict, answertest:UnitsAbsolute, answertest:UnitsStrictAbsolute,
         answertest:UnitsRelative, answertest:UnitsStrictRelative, input-type:units]
source: on-demand/Authoring/Answer_Tests/Units.md
---

# Units answer tests

For one `number*units` quantity (`12.3*m/s`); not lists, sets, matrices or equations. **SAns = the bare input name** (Units and UnitsStrict count sig figs as typed). **TANS must carry units** (`12.3*m/s` or `stackunits(12.3,m/s)`); no units = the test fails; units alone count as `1.0*units`. Every variable is a unit (even `Kj`); only abbreviations (`m`, not `meter`); `u` = micro; `l`/`L` litres.

**Units input** (`units`): valid only as `number*units` when TANS has units (and only without when it has none); units alone or `9.4*m-53*cm` invalid; keeps trailing zeros; case-sensitive, suggests `MHz`/`mHz`; `mindp`/`maxdp`/`minsf`/`maxsf` and `negpow` extra options.

- **Units** — the number by NumSigFigs, then the units; different but compatible units are converted to SI base units and pass (`25*g ~ 0.025*kg`). `TESTOPTIONS:` as NumSigFigs: `n`, `[n,m]`, `[n,0]`, `[n,-1]`. Traps: the number must be a decimal (`pi*s`, `m/4`, `sqrt(2)*m` fail on digits); wrong units fail with feedback, plus "number right" when it was (`0.025*g ~ 0.025*kg`).
- **UnitsAbsolute** — `|sa-ta| < tol` after conversion to base units. `TESTOPTIONS:` the tolerance; a bare number is in TANS's units (`0.1` with TANS in kJ means 0.1 kJ); with units they must be identical to TANS's (`5*kJ` for `-123*kJ`; `5*J` fails the test). Exact numbers are fine (`15/pi*kN/mm^2`).
- **UnitsRelative** — the number by NumRelative, same tol before and after conversion. `TESTOPTIONS:` the relative tolerance, a number, e.g. `0.01`.
- **UnitsStrict / UnitsStrictAbsolute / UnitsStrictRelative** — same options, but the units must equal TANS's: compatible units fail (`2.301*m ~ 2300.0*mm`), with no feedback on the units. Units are compared algebraically (`m/s/s` = `m/s^2`).

Traps for all: a bare number fails (`12.3`, `0.0`, feedback "no units"); units alone fail; `9.81+m/s` fails ("bad units"). Units, UnitsAbsolute, UnitsRelative print feedback on the units unless `QUIET: 1`. STACK marks KNOWN WRONG: temperatures are not converted (`142.8*C ~ 415.9*K` fails); `mamu` in TANS is not recognised as a unit.
