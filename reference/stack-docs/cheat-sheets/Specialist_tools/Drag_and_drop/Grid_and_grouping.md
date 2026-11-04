---
title: Drag-and-drop: grouping & grid (matching)
summary: Column-grouping and grid matching questions built on the parsons block + matchlib.mac — match_encode/match_decode and set-comparison.
covers: [block:parsons, input-type:parsons, maxima:match_encode, maxima:match_decode, maxima:match_column_set, maxima:match_set_row]
source: on-demand/Specialist_tools/Drag_and_drop/Grouping.md + Grid.md
---

# Drag-and-drop grouping & grid — cheat sheet

Two matching layouts of the `[[parsons]]` block (see [Question_block](Question_block.md) for the block itself; [Parsons](Parsons.md) for proof-ordering). Both use `stack_include("contribl://matchlib.mac");`.
- **Grouping** (`columns="3"`) — items go into columns, top-down; order *within* a column doesn't matter, column length varies.
- **Grid** (`columns="3" rows="2"`) — items go to *any* cell; row order can matter.

## Structure
Question variables — items as `["ID","displayed string"]` pairs; the ID is what you grade on:
```
stack_include("contribl://matchlib.mac");
steps: random_permutation([["f","\\(x^2\\)"], ["g","\\(x^3\\)"], ...]);
headers: ["Differentiable", "Continuous", "Discontinuous"];
ta: [["sq","sin"], ["abs","sqrt"], ...];   /* always COLUMN-grouped */
```
Question text — encode into the block JSON with **`match_encode`** (raw `{#...#}`):
```
[[parsons input="ans1" columns="3"]]
{ "steps": {#match_encode(steps)#}, "headers": {#headers#} }
[[/parsons]]
[[input:ans1]] [[validation:ans1]]
```
**Question note required** (steps are permuted): `{@map(first, steps)@}`.

## Input & PRT
- Input type **Parsons**; model answer `[ta, steps, headers]` (or `[ta, steps, cols]`; grid with index: `[ta, steps, cols, rows]`). **Set "Student must verify" = No and "Show validation" = No** (else the student sees raw state code).
- Feedback variable **`sans: match_decode(ans1)`** (grid: `match_decode(ans1, true)`) → 2-D array like `ta`.
- Compare *up to the irrelevant order*: `match_column_set(...)` (grouping — order within a column ignored) or `match_set_row(...)` (grid rows), then AlgEquiv. **Set the PRT node to Quiet: Yes** (raw-code feedback otherwise).

## Options
`clone="true"` (items reusable, with a bin), `transpose="true"` (horizontal on load), custom `"headers"` / `"available_header"`, `"index"` (fixes row order; length = `rows+1`). Four layouts total: Proof, Column grouping, Row grouping, Grid.
