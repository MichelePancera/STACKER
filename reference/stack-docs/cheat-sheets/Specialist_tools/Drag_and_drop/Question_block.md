---
title: The [[parsons]] block (reference)
summary: Parameters of the drag-and-drop block, parsons_encode/decode, the four layouts and state shape, and the JSON-key troubleshooting trap.
covers: [block:parsons, maxima:parsons_encode, maxima:parsons_decode, maxima:parsons_answer]
source: on-demand/Specialist_tools/Drag_and_drop/Question_block.md + Troubleshooting.md
---

# The `[[parsons]]` block — cheat sheet

A wrapper around the JS library **Sortable.js** for dragging pre-written blocks. Steps are `["key","string"]` pairs; you reference the `key`, the student sees the `string`. (Backslashes doubled in strings: `\\(...\\)`.) Usage in question text:
```
[[parsons input="ans1"]]
{# parsons_encode(proof_steps) #}
[[/parsons]]
```

## Maxima ↔ JSON bridge
- **`parsons_encode(steps)`** — list → JSON (hashed keys, hidden from page inspection) for the block.
- **`parsons_decode(ans1)`** — the input's JSON string → proof/construction object for the PRT.
- In qtests, build the value with **`parsons_answer([ta, proof_steps])`** — NOT the raw list.
- **Legacy → new** (2024072500): `stackjson_stringify`→`parsons_encode`, `proof_parsons_key_json`→`parsons_answer`, `proof_parsons_interpret`→`parsons_decode`. Old questions still work but should be upgraded (bulk test prompts you).

## Silent-failure gotcha
- **If everything shows in one yellow block, a JSON key is misspelled.** Keys must be a subset of `{"steps","options","headers","available_header","index"}` and must include `"steps"`. **STACK cannot validate this** — it's a silent failure.

## Key parameters
`input` (STACK input name), `columns`/`rows` (grid layouts — can't set `rows` without `columns`), `clone` (`"true"` = reusable items + bin), `transpose`, `height`/`width`/`aspect-ratio` (CSS), `log="true"` (records full move history + timestamps in the answer), `override-css`/`override-js`/`version` (customise/replace Sortable), `"options"` JSON key (Sortable options — but `ghostClass`/`group`/`onSort` are locked and silently ignored).

## State shape (for custom grading)
`{used, available}`. `usedState` shape by layout: **Proof** `(1,1,?)`, **Column grouping** `(n,1,?)`, **Row grouping** `(m,1,?)`, **Grid** `(n,m,1)`.

## Plots inside blocks
HTML `<img>` and STACK `{@plot(x^2,[x,-1,1])@}` work inside step strings (the URL resolves after value substitution).
