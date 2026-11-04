---
title: STACK-Maxima sandbox
summary: Testing question code in a desktop Maxima with STACK loaded — how answer tests are called there, and matching versions.
covers: [maxima:algebraic_equivalence, maxima:stackmaximaversion]
source: on-demand/CAS/STACK-Maxima_sandbox.md
---

# STACK-Maxima sandbox — cheat sheet

A desktop Maxima (wxMaxima) with STACK's libraries loaded, for offline debugging of question code copied from the question testing page. (Setup is install-time: clone the repo, load `stack/maxima/stackmaxima.mac` via `sandbox.wmx`; a correct load prints `[ STACK-Maxima started, library version ... ]` and `rand(...)` evaluates instead of staying unevaluated.)

## Calling answer tests in the sandbox
The Maxima function name is the test name prefixed **`AT`**: `ATAlgEquiv(x^2+2, x*(x+1))`, `ATInt(x^2, x*(x+1), x)`. Returns a 4-list:
```
[Valid, Result, Feedback, Note]
```
- **Valid** ≠ correct — it marks whether the attempt was *valid* (renders it invalid, not wrong).
- Feedback comes back as an untranslated language tag (`stack_trans(...)`), resolved later.
- **`algebraic_equivalence(ex1,ex2)`** is the bare equivalence check `ATAlgEquiv` wraps — use it when you just want true/false without the answer-test envelope.
- `display2d:true;` restores Maxima's 2-D display (STACK turns it off).

## Version matching (the thing that bites)
The sandbox must match your **server's** STACK version or behaviour diverges. `{@stackmaximaversion@}` and `{@MAXIMA_VERSION@}` in a question text report the installed versions; the doc front page shows the STACK code version. For deep debugging you can copy `STACK_SETUP(...)` from the server healthcheck page into the sandbox, but most users don't need to.
