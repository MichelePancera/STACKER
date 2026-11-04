---
title: Venn / set diagrams with randomised content
summary: Putting a Venn (or Euler) diagram whose numbers, labels and shaded region come from the question variables into a question — inline SVG for a static figure, [[jsxgraph]] boolean ops when the student must click it; plot() cannot shade. Both routes validated against the STACK-API 2026-08-26.
covers: [concept:venn-diagram, concept:set-diagram, concept:euler-diagram, concept:shaded-region,
         concept:inline-svg, block:jsxgraph, block:quid]
source: synthesised (own research + STACK-API validation, 2026-08-26 — see PROJECT_LOG.md); on-demand/Specialist_tools/JSXGraph/Binding.md (its click-to-shade example names Venn diagrams as the use case) and Graphics.md; full worked questions in reference/examples/on-demand/venn_diagram_randomised_{inline_svg,jsxgraph}.xml
---

# Venn / set diagrams — cheat sheet

**Pick the route by what the diagram is *for*:**

| The diagram is… | Route |
|---|---|
| the **stimulus** — numbers / elements / a shaded region are shown, the student answers in an ordinary input | **Inline `<svg>` in the question text.** No JavaScript, prints, works in feedback, and its output is visible to the `/render` check. |
| something the student must **click, shade or drag on** | **`[[jsxgraph]]`** with a custom binding — Binding.md's click-to-shade sector example is the template (see Route 2). |
| a sorting task with no picture ("put each element in A only / both / B only / neither") | `[[parsons]]` column grouping — `Drag_and_drop/Grid_and_grouping.md`. |

**Dead ends (checked):** STACK's `plot()` can draw circles (`[parametric, cos(t), sin(t), …]`) and place labels but **cannot fill a region** — Maxima's `draw` package is unsupported. STACK's own question library has Venn questions (HELM 35.1 "Sets", "Euler diagrams") but every one is a **static image with fixed numbers**, so there is nothing there to copy for randomisation. `[[geogebra]]` works (`set=` pushes values in) but needs an applet you author and host on geogebra.org, under a licence that differs from STACK's.

## Wire the randomness ONCE, in the question variables — both routes read it
```
n_ab: rand(4)+2;  n_a: rand(6)+3;  n_b: rand(6)+3;  n_out: rand(5)+1;   /* one count per region */
/* Which set expression is shaded: an equiprobable pick, so the CONCLUSION varies too.
   Each entry = [LaTeX to display, shading pattern over [A only, both, B only, neither]] */
regions: [["A \\cap B",[0,1,0,0]], ["A \\setminus B",[1,0,0,0]], ["(A \\cup B)'",[0,0,0,1]],
          ["A'",[0,0,1,1]], ["A \\cup B",[1,1,1,0]]];
k: rand(length(regions))+1;   shade_tex: regions[k][1];   shade: regions[k][2];
ta: ev(apply("+", shade*[n_a,n_ab,n_b,n_out]), simp);      /* the answer follows from the pattern */
cols: map(lambda([s], if is(equal(s,1)) then "#9ecae1" else "#ffffff"), shade);   /* SVG fills */
```
Display the expression as `\( {@shade_tex@} \)` — a Maxima **string prints bare** inside `{@ @}`, no quotes, no maths wrapper. **The question note must carry the counts AND which expression was shaded** (`{@[n_a,n_ab,n_b,n_out]@}, {@shade_tex@}`), or two variants that differ only in shading collapse into one.

## Route 1 — inline SVG (validated: /render + qtests, 5 seeds)
Paint in this order so the overlaps come out right: U rectangle → circle A → circle B (covers the lens) → the lens, i.e. circle A drawn through a `clipPath` of circle B → outlines → numbers.
```html
<svg width="380" height="230" viewBox="0 0 380 230">
  <defs><clipPath id="[[quid id='lens'/]]"><circle cx="230" cy="115" r="80"/></clipPath></defs>
  <rect x="5" y="5" width="370" height="220" fill="{@cols[4]@}" stroke="black" stroke-width="2"/>
  <circle cx="150" cy="115" r="80" fill="{@cols[1]@}"/>
  <circle cx="230" cy="115" r="80" fill="{@cols[3]@}"/>
  <circle cx="150" cy="115" r="80" fill="{@cols[2]@}" clip-path="url(#[[quid id='lens'/]])"/>
  <circle cx="150" cy="115" r="80" fill="none" stroke="black" stroke-width="2"/>
  <circle cx="230" cy="115" r="80" fill="none" stroke="black" stroke-width="2"/>
  <text x="105" y="121" font-size="18" text-anchor="middle">{#n_a#}</text>   <!-- one per region, plus A, B, U -->
</svg>
```
- **No MathJax inside SVG.** Labels are plain `<text>` holding `{#n#}` (the bare number) or a literal letter — never `{@n@}` or `\( \)` in there.
- **`[[quid id='…'/]]` for every `id` in the SVG** (it renders as `-quid_lens`): two copies of the question on one page would otherwise share a `clipPath` and shade each other.
- Inline `<svg>` survives Moodle's rendering — STACK's own library ships one in a question text (`Topics/LinearAlgebra/Proof/Proof-dot-product.xml`). Three sets: a third circle, and clip a clipped circle (`<g clip-path>` around it) for the triple region.

## Route 2 — `[[jsxgraph]]` (validated the same way; STACK bundles JSXGraph 1.5.0)
```
[[jsxgraph width="420px" height="260px"]]
var counts = {#[n_a, n_ab, n_b, n_out]#};  var shade = {#shade#};   // a Maxima list is a valid JS array literal
var board = JXG.JSXGraph.initBoard(divid, {boundingbox: [-4,2.5,4,-2.5], axis: false, showNavigation: false, showCopyright: false});
var fill = {fillColor: '#1f77b4', fillOpacity: 0.35, strokeWidth: 0, highlight: false, fixed: true};
var ring = {strokeColor: '#000000', strokeWidth: 2, fillOpacity: 0, highlight: false, fixed: true};
var U  = board.create('polygon', [[-3.8,-2.3],[3.8,-2.3],[3.8,2.3],[-3.8,2.3]], {fillOpacity: 0, vertices: {visible: false}, borders: {strokeColor: '#000000'}});
var cA = board.create('circle', [[-1,0], 1.7], ring),  cB = board.create('circle', [[1,0], 1.7], ring);
if (shade[0] === 1) board.create('curvedifference',   [cA, cB], fill);   // A only
if (shade[1] === 1) board.create('curveintersection', [cA, cB], fill);   // A and B
if (shade[2] === 1) board.create('curvedifference',   [cB, cA], fill);   // B only
if (shade[3] === 1) board.create('curvedifference', [U, board.create('curveunion', [cA, cB], {visible: false})], fill);   // neither
var txt = {fontSize: 18, anchorX: 'middle', anchorY: 'middle', fixed: true, highlight: false};
board.create('text', [-1.9, 0, String(counts[0])], txt);   // … one per region, plus 'A', 'B', 'U'
[[/jsxgraph]]
```
- `curveintersection` / `curveunion` / `curvedifference` accept circles, polygons and closed curves — **including each other** (nested clipping, JSXGraph ≥ 1.2.2), so any of the eight three-set regions is a short chain of them.
- **Comments inside the block: `//` only.** A `/* … */` anywhere in question text makes STACK refuse to run the question tests ("no longer supported").
- **Never write a literal `{#…#}` or `{@…@}` inside a comment** — JS or HTML. CASText evaluates it regardless and the build dies with a Maxima parse error (`received "."`). Both traps cost a failed build on 2026-08-26.
- **Clickable version:** hidden algebraic input, `[[jsxgraph input-ref-ans1="ans1Ref"]]`, a board `'down'` listener that toggles a region's `fillOpacity` and writes the `[0,1,0,0]`-style list into the input then dispatches `change` — Binding.md's sector example, same shape. Grade `ans1` against the pattern with an AlgEquiv flag; "must verify" and "show validation" off.
- The STACK-API returns the block as an **`iframes` entry, not inside `questionrender`** — don't look for the JavaScript in the rendered text.

## Grading and tests
Numerical (or algebraic) input with `tans: ta`; qtests `CT:{#ta#}` (full marks) and `CT:{#nU#}` — the whole group instead of the shaded part, a real student mistake. Solutions stay in the unit's own toolbox: counting regions, no inclusion–exclusion unless that is what is being taught.
