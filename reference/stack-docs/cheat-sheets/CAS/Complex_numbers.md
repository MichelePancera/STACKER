---
title: Complex numbers in STACK
summary: Displaying complex numbers correctly (display_complex/disp_complex/null), polar form (polarform_simp), and the simp-idempotency trap.
covers: [maxima:display_complex, maxima:disp_complex, maxima:polarform_simp, maxima:complex_exponentialp]
source: on-demand/CAS/Complex_numbers.md
---

# Complex numbers — cheat sheet

A complex number is a *sum of parts*, not one object, so display is subtle (real part left; `i` right of a numerical coefficient only; suppress `0+`, `1*`, and `+(-2)i`). The question option [sqrt(-1)](../Authoring/Question_options.md) sets the imaginary symbol.

## Displaying (inert forms — remove before answer tests!)
- **`display_complex(ex)`** — splits `ex` via `realpart`/`imagpart` and displays per convention. **Must assume `simp:true`**, so it simplifies the parts (`display_complex(1+2*%i/sqrt(2))` → \(1+\sqrt2\,i\)).
- **`disp_complex(a, b)`** — takes real `a`, imaginary `b` literally, mostly *without* simplifying: `disp_complex(2/4, 1)` → \(\tfrac{2}{4}+1\,i\). Use the atom **`null`** as a non-printing zero/one: `disp_complex(null, 2)` → \(2i\); `disp_complex(null, null)` → \(i\).
- **These are inert and NOT algebraically equivalent to `a+b*%i`** — strip them (e.g. in feedback variables) before any PRT test: `ev(p, disp_complex=remove_disp_complex)`. Wrap in `disp_parens(...)` to force brackets around a whole complex number.

## Polar / exponential form
- **`polarform` does NOT simplify r and θ under `simp:false`**, and re-simplifying pushes it *back* to Cartesian (because `ev(...,simp)` isn't idempotent across the PHP↔Maxima round-trips). **Use `polarform_simp(ex)`** instead → \(\sqrt2\,e^{i\pi/4}\). (Positive reals stay real; `r=1` is hidden.)
- **`complex_exponentialp(ex)`** — strict test for \(r e^{i\theta}\) form (`r≥0`, `-π<θ≤π`, negatives as `r e^{iπ}`). Needs `simp:false`, so test with **`ATCasEqual(complex_exponentialp(ans1), true)`** — NOT AlgEquiv, which would simplify `ans1` back to Cartesian before the predicate runs.
