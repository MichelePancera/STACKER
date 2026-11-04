---
title: Error trapping (errcatch in feedback variables)
summary: How to condone runtime errors from a student's answer using errcatch, and RUNTIME_ERROR vs RUNTIME_FV_ERROR.
covers: [maxima:errcatch]
source: on-demand/Authoring/Error_trapping.md
---

# Error trapping — cheat sheet

A student answer can throw mathematical errors — division by zero, `tan(%pi/2)`, etc. A runtime error **in a PRT node stops the tree** and shows the student a `[RUNTIME_ERROR]`. Usually errors matter and shouldn't be hidden — but sometimes they're inevitable and must be condoned.

## The pattern: catch in the feedback variables
An error in a feedback variable does NOT stop the PRT (it's flagged `[RUNTIME_FV_ERROR]` only). So wrap the risky evaluation there with `errcatch`:
```
sa1: errcatch(tan(ans1));
```
- If it errored (e.g. `ans1 = %pi/2`), `sa1` is the empty list `[]`.
- Otherwise `sa1` is a one-element list; use `first(sa1)` in the PRT.

Then guard: add a node testing whether `sa1` is empty, or an `if` in the feedback variables, to decide whether the rest of the PRT should run. **The default is to show errors** — condoning one is opt-in, so it always costs an extra clause/node.
