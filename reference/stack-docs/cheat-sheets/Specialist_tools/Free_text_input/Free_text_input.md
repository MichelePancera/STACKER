---
title: Free-text input (ascii block, filters, extractors)
summary: Capturing typed text/proofs, and the [[ascii]] block's filters and [[extractor]] blocks that route parts of it to auto-graded inputs.
covers: [input-type:freetext, block:ascii, block:extractor, block:filter, option:manualgraded]
source: on-demand/Specialist_tools/Free_text_input/{Authoring,Calculation,Extractors}.md
---

# Free-text input — cheat sheet

A freetext input holds typed text (a proof, working). By itself it's **manually graded** (`manualgraded:true` default → whole question manual). The power is the **`[[ascii]]` block**, which processes the text and can *extract* parts to auto-graded inputs.

## Layout
Wrap input + preview in `<div class="free-text-container">` (side by side):
```
[[input:ans1]] [[validation:ans1]]
[[ascii input="ans1"]]
  [[extractor targetinput="ans2" type="lastexpr"/]]
[[/ascii]]
```
Recommended `ans1` settings: freetext type, box size 80–100, must-verify No, show-validation No, extra options `monospace:true, manualgraded:false`.

## Filters (inside [[ascii]])
- Default (when NO filter is declared) is `markdown-math` — processes markdown + AsciiMath, `aligneq` transform aligns multi-line maths on the first `=`.
- **Declaring any filter disables that default**, and **order matters**. To let students embed calculations, declare both, calculation first:
```
[[filter type="calculation" /]]           /* evaluates {@...@} client-side */
[[filter type="markdown-math" transforms="aligneq" /]]
```

## Extractors (route text → a hidden STACK input)
Send a piece of the text to an auto-graded input (hidden via `<p style="display:none">[[input:ans2]]</p>`, but its `[[validation]]` still shows extraction/syntax errors). Types:
- `lastexpr` — the last line of mathematics.
- `regexmatch` with `regex="..."` — everything after a pattern (e.g. `"^\\s*Characteristic polynomial\\s*=\\s*"`).
- `laststringremainderwhitespace` with `search="a ="` — simpler than regex.

This is the pragmatic middle ground: extract the key answer(s) automatically, still have the student fill the final answer as in a classic question. PRT then grades the extracted input (e.g. `ATEqualComAss(ans2, ta2)`; guard `if equationp(ans2) then rhs(ans2) else ans2`).

## Worked solution & hints
Static preview via `[[ascii]]{@ta1@}[[/ascii]]` (teacher answer as a `castext` string). Student guidance via `[[hint]][[commonstring key="free_text_fact"/]][[/hint]]`.
