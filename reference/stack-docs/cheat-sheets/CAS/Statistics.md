---
title: Statistics support
summary: The optional Maxima stats packages (may be disabled on a server) and STACK's mode function.
covers: [maxima:mode, concept:statistics]
source: on-demand/CAS/Statistics.md
---

# Statistics support — cheat sheet

Maxima's `stats`, `distrib`, `descriptive` packages provide statistics functions (see Maxima's own docs for the functions). STACK loads them itself: never call `load`, which STACK forbids.

- **They may be unavailable**: included by default, but some server admins disable them (a Maxima release once shipped without them and broke STACK), so don't assume they load.
- **`descriptive`'s plotting functions (boxplot, scatterplot) are NOT supported** by STACK.
- STACK adds **`mode`** — the modal value of a list.
