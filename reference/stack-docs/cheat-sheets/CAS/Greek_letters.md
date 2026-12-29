---
title: Greek letters
summary: How Greek letters are named in STACK, and which ones collide with existing Maxima functions.
covers: [maxima:pi, concept:greek-letters]
source: on-demand/CAS/Greek_letters.md
---

# Greek letters — cheat sheet

Greek letters are their English names: `alpha, beta, gamma, ..., omega` (upper case = capitalised first letter: `Alpha, Beta, ...`).

## Never a question variable's name
`mu: rand(5)` lets a student who types `mu` see and use its value: STACK lets everyone type Greek names. Name it `mu1` (see [Variables](../Authoring/Variables.md)).

## Name collisions (the trap)
Several Greek names are ALREADY Maxima functions — using them as plain variables can misbehave:
- `beta` (beta function), `gamma` (gamma function), `delta` (Dirac delta, Laplace only), `zeta` (Riemann zeta), `lambda` (defines an unnamed function!), `psi` (digamma, odd `psi[n](x)` syntax — STACK deletes it so `psi` is a free variable).
- **`pi` is bound to the constant** (= Maxima's `%pi`); the golden mean \((1+\sqrt5)/2\) is `%phi`.

You currently **cannot "undefine" these** to turn a built-in name back into a plain variable — choose a different name (or `texput` a substitute) if you need one of these as a free symbol.
