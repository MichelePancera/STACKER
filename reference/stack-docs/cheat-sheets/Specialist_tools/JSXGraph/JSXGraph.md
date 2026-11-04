---
title: JSXGraph plots & block
summary: The [[jsxgraph]] block — how STACK differs from plain JSXGraph (divid, jc.snippet, {#..#} value embedding) and links a graph to an input.
covers: [block:jsxgraph, input-type:algebraic, maxima:bind_point, option:forbidfloat]
source: on-demand/Specialist_tools/JSXGraph/{Author_quickstart,Question_block,Basic_plots,Example_plots}.md
---

# JSXGraph plots & block — cheat sheet

Interactive JS diagrams in a `[[jsxgraph]]` block (assumes you know JSXGraph itself). **Do NOT use an HTML-aware editor** — `<`, `>`, `&` break the question; use plain text.

## What STACK changes vs plain JSXGraph
- **`initBoard`'s first argument must be `divid`** (STACK generates a unique div id per board — also available as `BOARDID` — so multiple/duplicated questions don't clash). No `<script>` tags.
- **Plot a function via `board.jc.snippet('{#fx#}', true, 'x', true)`** then `functiongraph` — you can't `functiongraph` a raw expression directly.
- **Embed Maxima values with `{# var #}`** (raw, valid JS), NOT `{@ @}` (pretty LaTeX). E.g. `board.create('point', {# A_init #}, ...)`. **`%pi`/`%e` are not valid JS** — `float(...)` them first. JS uses `a**x`, not Maxima's `a^x`.

## Linking to an input
```
[[jsxgraph input-ref-ans1="ref_A"]]
  ... var pA = board.create('point',[2,-1],{snapToGrid:true,snapSizeX:0.2,snapSizeY:0.2});
  stack_jxg.bind_point(ref_A, pA);
[[/jsxgraph]]
[[input:ans1]] [[validation:ans1]]
```
- `input-ref-ans1="ref_A"` links input `ans1` to the JS variable `ref_A`; `bind_point` binds the object. (Fuller binding + custom objects: [Binding](Binding.md).)
- **Set "Forbid floats" = No** (JSXGraph is floating-point) and grade with a **numerical answer test** (`NumAbsolute`/`NumRelative`) — even snapped values come out like `1.2000000000000002`.
- **Blank inputs**: an untouched object gives no value. Ensure the initial position isn't a correct answer; if several objects share an answer, group them with `stack_jxg.define_group([pA, pB])` so touching one fills all.
- Hide the input once done (`<p style="display:none">...`); turn off show-validation/must-verify; `hideanswer` to hide the teacher answer.

## Inside the block — traps found live (2026-08-26)
- **Comments: `//` only.** A `/* … */` anywhere in question text (the block included) makes STACK refuse to run the qtests. And **a literal `{#…#}` / `{@…@}` inside a comment is still evaluated** — build error (`received "."`). Describe the tag in words.
- **Inject whole Maxima values:** `var counts = {#[n_a, n_b]#};` is a valid JS array literal; a Maxima string via `{#s#}` arrives *with* its quotes, i.e. a valid JS string literal.
- **Shaded regions (Venn diagrams, regions of integration):** `curveintersection` / `curveunion` / `curvedifference` on circles, polygons and closed curves — nestable. STACK bundles JSXGraph 1.5.0, which has them. Worked recipe: `Specialist_tools/Venn_diagrams.md`.
- The block renders as a sandboxed iframe: the STACK-API's `/render` returns it under `iframes`, not inside `questionrender`.

## Block options & workflow
`width`/`height`/`aspect-ratio` (relative dims allowed — use `vh` for relative height; set exactly one length with `aspect-ratio`); default `500px×400px`. `style='empty'` removes the boundary box. **Dev tip**: build the graph in a standalone `.html` with the JSXGraph CDN first, debug with the browser console (Ctrl+Shift+C), then "STACKify" — copy the `<script>` body in and change the board id to `divid`. JSXGraph can also render in feedback (a false-branch plot comparing `{#ans1#}` to the target).
