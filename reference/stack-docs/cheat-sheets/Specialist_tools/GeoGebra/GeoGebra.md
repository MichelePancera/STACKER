---
title: GeoGebra input
summary: Linking a hosted GeoGebra applet to STACK inputs via the [[geogebra]] block — set/watch/remember, the strict naming conventions, and the float/string gotchas.
covers: [block:geogebra, input-type:geogebra, maxima:ntupleify]
source: on-demand/Specialist_tools/GeoGebra/GeoGebra.md + Question_block.md
---

# GeoGebra input — cheat sheet

Embed a publicly-hosted geogebra.org applet and link its objects to STACK inputs. **Do NOT use an HTML-aware editor** (turn Moodle's editor off, edit raw HTML) — it breaks the block. GeoGebra's licence differs from STACK's (your responsibility).

```
[[geogebra set="c,m" watch="ans1" remember="A,B"]]
params["material_id"]="anr6ujyf";   /* the id from the applet URL */
[[/geogebra]]
```

## The three sub-tags
- **`set="..."`** — push STACK-computed values INTO the applet on load (initial values must exist in the applet). Only points/values; **angles can't be set — set points instead**.
- **`watch="..."`** — a STACK input LISTENS to an applet object. Points → **algebraic input, floats allowed** (access as `A[1]`, `A[2]`); numbers/angles → algebraic or numerical, **floats allowed** (angles in radians).
- **`remember="..."`** — save/restore applet state across reloads. **Requires a string input literally named `remember`**, model answer `""`, extra option `hideanswer`; its values are NOT available to the PRT.

## Silent-failure gotchas
- **Strict naming, unchecked**: names must match in STACK and GeoGebra (no checking — a mismatch silently *creates* the object in GeoGebra). **Values lowercase; Points Uppercase**; a point is a **list** in STACK (`D:[2,3]`). Angles: lowercase Latin names (not Greek unicode), in radians — for a visible Greek angle, keep a parallel hidden Latin variable to watch.
- **Set "Forbid floats" = No** on any input fed by GeoGebra (it returns floats), and grade with a **numerical test** (`ATNumAbsolute(ans1*m, -1, 0.1)`), not exact AlgEquiv.
- Coordinates: use `ntupleify(ans1)` so a student typing `(2,3)` (an `ntuple`) matches the list — see [Maxima_background](../../CAS/Maxima_background.md#sets-lists-sequences-n-tuples).

## `set` double-underscore keywords
`A__fixed` (unmovable), `A__preserve` (keep GeoGebra's definition — e.g. keep a point on its circle / a slider in range), `a__hide`/`a__show`, `A__novalue` (hide/show only, don't set). Combine freely (`A__hide__fixed`); order irrelevant.

Sizing: block header `width`/`height`/`aspect-ratio` (iframe) vs `params["width"]`/`params["height"]` (applet section); default `500px×400px`. Note GeoGebra booleans arrive as `0`/`1`, not true/false.
