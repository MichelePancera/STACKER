---
title: Parson's problems (drag and drop)
summary: Assemble pre-written blocks into a correct order/tree (e.g. a proof); how to wire the block, input, PRT and test case.
covers: [input-type:parsons, block:parsons]
source: on-demand/Specialist_tools/Drag_and_drop/Parsons.md
stale: "Proof-library constructors evolve between STACK versions — verify against live STACK. The older `proof_c` constructor is NOT in current docs; current constructors are `proof(...)` and `proof_iff(...)` from prooflib.mac."
---

# Parson's problems — cheat sheet

Student drags pre-written blocks into the correct order (a list, or a tree for proofs). Needs `stack_include("contribl://prooflib.mac");` (the local form, see [Inclusions](../../Authoring/Inclusions.md)).

## Question variables
- `proof_steps: [["key","displayed text"], …];` then `proof_steps: random_permutation(proof_steps);` to shuffle display.
- Teacher answer, ordered: `ta: proof("key1","key2", …);`
- **Backslashes inside the block strings must be doubled** — they are Maxima strings: `\\(`, `\\[`, `\\qquad`, `\\mathbb{Z}`.
- Commuting sub-proofs (e.g. an iff proof whose two halves may swap): build with `proof_iff(A,B)` (A,B are sub-proofs or keys); then `tal: proof_alternatives(ta);` gives every valid ordering (recurses over sub-proofs), and `tas: setify(map(proof_flatten, tal));` flattens them.

## Question text
```
[[parsons input="ans1"]]
{# parsons_encode(proof_steps) #}
[[/parsons]]
<p>[[input:ans1]] [[validation:ans1]]</p>
```
The parsons block uses **`{# #}`** (Maxima), not `{@ @}`.

## Input `ans1`
Type **Parsons**; model answer is the list `[ta, proof_steps]`; set *Student must verify* = No and *Show the validation* = No.

## PRT
Feedback variable `sa: parsons_decode(ans1);` (student answer arrives as a JSON string → proof object), then grade with `ATAlgEquiv(sa, ta)`.

**This is all-or-nothing — usually the wrong default.** A student who swaps two
neighbouring blocks scores the same as one who submitted the proof backwards. To
give partial credit from the edit distance instead (and to show the student which
block to move), see [Proof assessment](Proof_assessment.md).

## Test case (qtest)
Build the input value with **`parsons_answer(ta, proof_steps)`** — never the raw `[ta, proof_steps]` list (that form is only valid as the input's *model answer* field, not as an encoded submission).

## Question note
`{@ map(first, proof_steps) @}`
