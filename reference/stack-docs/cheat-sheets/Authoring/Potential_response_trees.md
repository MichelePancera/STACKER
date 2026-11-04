---
title: Potential response trees (PRTs)
summary: The grading algorithm — feedback variables, nodes/answer tests, scores & penalties, accumulating feedback, follow-through marking, answer notes, feedbackstyle, and halting with %stack_prt_stop_p.
covers: [maxima:%stack_prt_stop_p, answernote, feedbackstyle]
source: on-demand/Authoring/Potential_response_trees.md
---

# Potential response trees — cheat sheet

A PRT (an acyclic directed graph of nodes) establishes properties of the student's answer and assigns outcomes. Each node compares two expressions with one [answer test](Answer_Tests/index.md) → true/false branch. A tree runs only once ALL inputs it relies on are valid and submitted (first submit validates, second assesses).

## Feedback variables (run before the tree)
Assembled in order: question variables → input values → feedback variables. Use them to massage the student answer before testing, and to trap errors.
- **Don't name an FV after an input** (see [Variables](Variables.md)) — breaks raw-value answer tests.
- An FV error does NOT stop the PRT; it's flagged `[RUNTIME_FV_ERROR]`. A *node* runtime error DOES stop the tree → `[RUNTIME_ERROR]` shown to the student. So evaluate anything that might throw (e.g. `tan(%pi/2)`) in the FV with `errcatch` first — see [Error trapping](Error_trapping.md).

## Each node/branch can
1. adjust the score (set/add/subtract; may be a variable), 2. add student feedback, 3. set the **answer note**, 4. pick the next node or stop.

## Scores & penalties
- Each PRT returns a raw score in [0,1] (clamped `min(max(s,0),1)`), then ×**Question value**; the question score sums over PRTs.
- **Penalty** (default 0.1) is deducted per different valid wrong attempt to reward persistence. If score=1 the penalty is forced 0. Set a branch penalty to 0 explicitly to *remove* penalty for that outcome. The student is given the **maximum** penalty-adjusted score across attempts, so extra attempts never make them worse off.
- Score is based only on current input values — not previous attempts or attempt number.

## Feedback accumulates along the path
Every branch taken contributes its feedback, in order, to **one** message — a later node's text is appended, it does not replace an earlier node's. So when you re-route a branch that already carried a message into a new node, **move** that message rather than leaving it: otherwise the student reads the old verdict and the new one together. Answer notes accumulate the same way (`prt1-1-F | prt1-2-T`), and a qtest's `<expectedanswernote>` is matched against the **last** note in the path — not the whole path, and not "appears anywhere in it". Two consequences: a case expecting the terminal note keeps passing when you insert a node *ahead* of it, but a case expecting the note of a node the tree merely passes *through* **fails**, even though that note is right there in the path. So a node whose true branch continues to a later node (e.g. one added only to choose feedback, scoring `+0`) silently invalidates every existing case written as if that node were the end. Set `<quiet>1</quiet>` on the added node to suppress the answer test's own display (e.g. `ATMatrix`'s red-underlined wrong entries) appearing twice.

## Follow-through marking (full marks for an answer right for the student's own earlier answer)
Add ONE node rather than rewriting the test, so a correct answer takes exactly the path it took before:

| node | test | true | false |
|---|---|---|---|
| 0 (existing) | `ansN` vs the teacher's answer | full marks, stop | **continue to node k** (was: stop) |
| k (new) | `ansN` vs `ft`, where an FV computes `ft` from the *earlier* input | full marks, stop, "counted once, at the earlier step" | 0, stop, the message node 0 used to give |

**The cost, and it is not optional:** naming the earlier input makes the PRT depend on it, so a blank earlier box now means this PRT does not run *at all* and the later part scores nothing. Confine follow-through to parts that are genuinely determined by an earlier answer (a guided chain), not to parts that merely re-express data the student was given. `allowempty` on the earlier input removes the cost but changes what "blank" means for every PRT reading it — the docs warn against routine use.

## Answer note
A tag recording the path through the tree, for reporting. **Must be non-empty and unique per node.** **Must NOT depend on any variable** (variants must group together regardless of random values). **Never use `;` or `|`** (they split the reporting summary).

## feedbackstyle (PRT option)
Feedback = `[Generic] [Runtime errors] [PRT feedback] [Score]`. Values: `0` Formative (no generic, no score contribution), `1` Standard (respects quiz setting), `2` Compact (symbol, uses `<span>` — **no block-level HTML inside or it breaks**), `3` Symbol only.

## Halting a PRT: `%stack_prt_stop_p`
Defaults to `false` per PRT; set it `true` at the end of the FV to "bail out" (no score, no feedback, no penalty) — the only place you can. E.g. with `allowempty` inputs:
```
%stack_prt_stop_p: if is(ans1=EMPTYANSWER) then true else false;
```
Bail-out note is `prt1-bail` (vs `!` meaning the PRT never executed). Useful for formative PRTs across multiple optional inputs. **Formative PRT** = a tree that gives feedback but no mark and no "Correct, well done" generic.
