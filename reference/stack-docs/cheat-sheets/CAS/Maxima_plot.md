---
title: Maxima-generated plots (plot)
summary: The plot() wrapper for plot2d — supported options, the alt-text trap for "identify this curve" questions, sizing, and piecewise/discrete plots.
covers: [maxima:plot, option:alt, option:size, option:margin]
source: on-demand/CAS/Maxima_plot.md
---

# Maxima plots — cheat sheet

`plot(...)` wraps Maxima's `plot2d`: names the image file, puts it on the server, returns a URL. Use in CASText: `{@plot(x^2,[x,-1,1])@}`. Not all `plot2d` features are exposed. gnuplot renders an SVG.

## Silent-failure gotcha
- **The default alt-text CONTAINS the function**: "STACK auto-generated plot of x^2 ...". So a question asking "give the expression for this curve" **leaks the answer to screen-readers/source**. Set alt-text explicitly: `plot(x^2,[x,-2,2],[alt,"a parabola"])`. (Language strings can't go directly in `alt` — build a `castext(...)` variable first and pass that.)

## Common form
```
plot([x^2, sin(x)], [x,-1,1], [y,0,2])   /* list = multiple curves; [y,..] clips range */
```
- Suppress the centering wrapper div: `[plottags,false]`. Legend is OFF by default in STACK — `[legend,true]` to restore.
- **Size/margin (plot-only)**: `[size,250,250]`, `[margin,5]` (one value for all four gnuplot margins; `[margin,0]` crops labels).
- Supported options include: `xlabel, ylabel, label, legend, levels, color, style, point_type, nticks, logx, logy, axes, box, yx_ratio, xtics, ytics, same_xy, adapt_depth`. (`ylabel` rotates 90°; use `label` for a horizontal y-label.) Grid via `grid2d`.

## Piecewise / discontinuous
- `if`-defined piecewise draws a vertical line at the jump. For a true discontinuity use `unit_step`/`kron_delta`: `pg2(x):= f0*unit_step(x0-x) + f1*unit_step(x-x0) + und*kron_delta(x,x0)`.
- Open/closed endpoint dots: add `[discrete,[[x0,val]]]` series with `[style, lines, points]`, `[point_type, circle, bullet]`.
- Multiple plots: wrap in a `[[foreach]]` block.
- Implicit/contour plots must use variable names `x` and `y`.
