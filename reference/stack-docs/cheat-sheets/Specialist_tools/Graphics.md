---
title: Plots & graphics (overview)
summary: The ways to put images into CASText, and what's not supported.
covers: [concept:graphics]
source: on-demand/Specialist_tools/Graphics.md
---

# Plots & graphics — cheat sheet

Images/plots go in any CASText field (question, worked solution, feedback). Five routes:
1. **External image** — HTML `<img>` tag.
2. **[Maxima plot](../CAS/Maxima_plot.md)** — the `plot` command (subset of `plot2d`). Curves, parametric circles, labels — **it cannot fill/shade a region**.
3. **[JSXGraph](JSXGraph/JSXGraph.md)** — dynamic/interactive diagrams; the only route where the student can act on the figure.
4. **Graph theory** — build discrete graphs from combined discrete + line `plot` calls.
5. **Inline `<svg>` written straight into the CASText** (validated 2026-08-26) — fills, positions and labels can come from Maxima values (`{@string@}` prints a string bare, `{#n#}` a bare number); the only way to *shade* a region with no JavaScript. Use `[[quid]]` for any `id` inside it; no MathJax inside SVG text. Worked recipe: [Venn_diagrams](Venn_diagrams.md).

Notes: the Maxima `draw` package is **not supported**. Since v4.0, `{#...#}` tags can feed 3rd-party scripts.
