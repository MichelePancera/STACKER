---
title: STACK-JS (client-side parsing & listeners)
summary: stack_mp_lite (Maxima→JS translation) and stack_js DOM/validation helpers for the sandboxed IFRAME.
covers: [maxima:stack_mp_lite, maxima:stack_js, block:validator]
source: on-demand/Specialist_tools/STACK-JS/{STACK_MP_LITE,Validation_state_listener}.md
---

# STACK-JS — cheat sheet

Client-side JS that runs inside STACK's sandboxed IFRAME (JSXGraph/GeoGebra/`[[javascript]]`). Two pieces:

## stack_mp_lite — parse Maxima syntax in JS
For turning a Maxima expression into something else client-side (e.g. a plottable JS function). Import it (not loaded by default):
```
import * as stack_mp_lite from '[[cors src="stackmplite.min.js"/]]';
let parsed = stack_mp_lite.parse_decimal_dot("{#rhs(ode2(...))#}");
let translated = parsed.toJS({variables:{"%k1":"c1.Value()", "%k2":"c2.Value()", "x":"x"}});
let f = (x) => eval(translated);
```
- "Lite" = no program flow (`if`/`do`), no multiple statements, no eval flags. **Not for grading student input.**
- Output functions: `toString` (Maxima, tunable separators), `translate` (custom function/operator/variable maps — warns on the console for anything unmapped, handy for catching a forgotten variable), `toJS` (fills JS Math library), `toJessieCode` (fills JSXGraph math). Knows `sin/cos/sqrt/%e` already; you map the rest.

## stack_js — talk to the STACK question from the IFRAME
Because the graph is in an IFRAME it can't touch the parent DOM directly:
- **`stack_js.get_content(id)`** → Promise of a parent element's content (async → `.then`; `null` = not present). Use it to react to PRT feedback (a named `<span>`/`<div>` in a feedback node — name it via `[[quid]]`).
- **`stack_js.register_validation_state_listener(...)`** — fire on validation start/complete so you can grey out, discard, or (re)plot a curve in response to *instant validation* feedback (e.g. a [bespoke validator](../../CAS/Validator.md) that emits a hidden JSON `<div>` of points).

**Keep the validation phase light** — every extra task there makes validation less instant. (The traditional alternative is PRT-feedback plots loaded on page-load, needing no listeners.)
