---
title: Grading a Parsons proof continuously (proof_assessment / Damerau-Levenshtein)
summary: Give partial credit on a drag-and-drop proof from its edit distance to the correct order, instead of all-or-nothing.
covers: [maxima:proof_assessment/proof_assessment_display/proof_alternatives/proof_damerau_levenstein, input-type:parsons]
source: synthesised — measured against the local STACK-API, 2026-09-07 (no single on-demand page covers this; the Parsons page only points at it)
---

# Grading a Parsons proof continuously — cheat sheet

The default wiring on [Parsons](Parsons.md) grades with `ATAlgEquiv(sa, ta)`: the
ordering is either exactly right or worth nothing. `prooflib.mac` already ships a
better tool, and this sheet is how to use it.

## What proof_assessment actually gives you

```
sa:  parsons_decode(ans1);                       /* student's proof object   */
asr: proof_assessment(sa, proof_alternatives(ta));
pd:  first(asr);      /* NUMBER OF EDITS from the closest valid ordering     */
saa: second(asr);     /* the narrative: which block to move, and where       */
```

`proof_assessment` runs `proof_damerau_levenstein` against **every** ordering you
pass it and returns the best match, so `proof_alternatives(ta)` handles commuting
sub-proofs (`proof_iff`) for free — you never enumerate them yourself.

Two things worth knowing, because they decide whether the number means anything:

- It compares **list elements, not characters**, so ordinary multi-character keys
  (`"block1"`, `"block2"`, …) are fine. No need to rename blocks to single letters.
- It is **Damerau**, so an adjacent transposition costs 1, not 2.

Measured costs (9-block proof, local STACK-API):

| what the student did | edits |
|---|---|
| perfect | 0 |
| swapped two neighbouring blocks | 1 |
| used a distractor instead of a required block | 1 |
| left a block out | 1 |
| dragged one block across the whole proof | 2 |
| two independent slips | 2 |
| submitted the proof backwards | 8 |

So **one edit ≈ one student mistake**, which is what makes it fair to grade on.

## The PRT: one node, one formula

A PRT node's score field accepts a **feedback variable**, not just a literal — so
you do not need a ladder of nodes with hand-tuned thresholds. Verified against the
local API.

Feedback variables:
```
sa: parsons_decode(ans1);
sa_flat: args(proof_flatten(sa));
is_empty: emptyp(sa_flat);
asr: if is_empty then [1, sa] else proof_assessment(sa, proof_alternatives(ta));
pd: first(asr);
saa: second(asr);
n: length(args(proof_flatten(ta)));    /* proof length — do not hard-code */
pmin: 0.5;                             /* THE dial: below this, no credit  */
praw: max(0, 1 - pd/n);                /* 1 when perfect, -1/n per edit    */
pscore: if praw >= pmin then praw else 0;
```

**Write the cutoff as `>=`, never as `praw < pmin`.** `<feedbackvariables>` is not
CDATA-wrapped, so a literal `<` makes the file invalid XML and the API rejects it
outright with "does not contain valid XML" — no hint as to where. Confirmed the
hard way, 2026-09-07.

**`<feedbackvariables>` needs a `<text>` child, same as every other CASText field**
(`<feedbackvariables><text><![CDATA[...]]></text></feedbackvariables>`, not the
CDATA dropped straight inside `<feedbackvariables>`). Skipping `<text>` does NOT
error — the whole block silently never executes, so `pd`, `pscore` etc. stay
unevaluated symbols. For this recipe specifically that surfaces as a confusing
`ATAlgEquiv_SA_not_logic`-style error from `proof_assessment`/`ATAlgEquiv`, which
reads like a Parsons-decode or boolean-comparison bug but isn't — check the
`<text>` wrapper first. Found the hard way authoring a three-Parsons-proof
question, 2026-09-09; confirmed against the docs' own minimal worked example,
which fails identically without it.

**Prefer three nodes to two, when converting an existing question.** Keep the
author's `AlgEquiv(pd, 0)` node and its "correct" feedback exactly where it is,
and hang the partial credit off its *false* branch. A perfect answer then takes
the path it always took, with the wording the author wrote; only imperfect
answers reach new code.

Node 0 — guard the empty submission first, so a blank answer scores 0 instead of
being handed to the distance code:

| field | value |
|---|---|
| answertest | `AlgEquiv`, `sans` = `is_empty`, `tans` = `true` |
| true | score 0, stop (feedback: "no ordering submitted") |
| false | next node 1 |

Node 1 — award the formula. The test is trivially true; all the grading lives in
the score field:

| field | value |
|---|---|
| answertest | `AlgEquiv`, `sans` = `is(pd>=0)`, `tans` = `true` |
| truescore | `pscore` ← **the variable name, not a number** |
| truefeedback | `{@proof_assessment_display(saa, proof_steps)@}` |

`proof_assessment_display` renders arrows showing exactly which block to move
where — it is the reason to prefer this over any hand-rolled comparison, and it
costs nothing extra once `saa` is in hand.

## Tuning it: `pmin` is the only dial

Leave the slope alone and move `pmin`. It is expressed in the same units as the
mark — a fraction of full credit — so it reads as "a proof worth less than this
is worth nothing", which is the sentence you actually want to argue about. One
number, one line, no other part of the PRT changes.

Measured on a 9-block proof with `pmin: 0.5`:

| edits | raw | awarded |
|---|---|---|
| 0 | 1 | **1** |
| 1 | 0.889 | **0.889** |
| 2 | 0.778 | **0.778** |
| 4 | 0.556 | **0.556** |
| 5 | 0.444 | **0** ← cutoff |
| 8 (reversed) | 0.111 | **0** |

Raising `pmin` toward 1 makes the question stricter (at 1 it is back to
all-or-nothing); lowering it toward 0 restores the long generous tail. Keep one
value across a question bank so students meet a consistent rule — the *per-part*
weighting belongs in the PRT's `<value>`, never in this formula.

Short proofs are graded harshly by a proportional rule: on a 3-block proof one
misplaced block costs a third of the marks and two score nothing at `pmin: 0.5`.
Worth checking `n` before settling the cutoff.

## Gotcha: your existing qtests will now fail — in two ways

**The scores.** Every test case that asserted `expectedscore 0` for a near-miss
was recording the old all-or-nothing behaviour. After conversion a one-edit
answer scores `1 - 1/n`, not 0.

**The answer notes, which is the one that catches people out.** Inserting the
empty-submission guard ahead of the distance test renumbers every node, so a
qtest fails on `expectedanswernote` while its score is perfectly correct. The
mapping is structural, so derive it rather than copying what the engine prints:

| old PRT | old note | new note |
|---|---|---|
| 1 node (just `pd=0`) | `N-1-T` perfect | `N-2-T` |
| | `N-1-F` anything else | `N-3-T` |
| 2 nodes (guard already present) | `N-1-T` nothing submitted | unchanged |
| | `N-2-T` perfect | unchanged |
| | `N-2-F` anything else | `N-3-T` |

STACK matches `<expectedanswernote>` against the *last* note in the path only, so the terminal note alone is enough — see `Potential_response_trees.md`.

## Write the near-miss test in Maxima, not in block names

The perturbation worth keeping is an adjacent swap, and it can be expressed
against the teacher's own answer so it survives a rename or a change of
randomisation:

```
parsons_answer(apply(proof, block([L], L: args(proof_flatten(first(tal))),
                                  append([L[2],L[1]], rest(L,2)))), proof_steps)
```

That is exactly one edit, so it asserts `1 - 1/n`. Clone the question's own
all-correct test case and override only the Parsons input — every other part
keeps a correct answer, so the new case probes one PRT and nothing else.

## Gotcha: an untagged feedback string blocks every test

If any feedback in a multilang question has no `[[lang]]` block, the STACK-API
sets `isupgradeerror` and refuses to run *any* qtest — with a message about
language tags that says nothing about tests. Two things follow:

- Emit new feedback using the code strings **the question already uses**. They
  are not uniform: `code='en'`+`code='it'` in most questions, `code="en,other"`
  in others. Read them, never hardcode.
- `stackcheck.py`'s `strip_lang` only matches single-quoted `en`/`it`, so on a
  question written with `code="en,other"` it unwraps one language and leaves the
  other, manufacturing this error on a file that is fine. `/test` does not need
  the text reduced to one language — send it as it stands.
