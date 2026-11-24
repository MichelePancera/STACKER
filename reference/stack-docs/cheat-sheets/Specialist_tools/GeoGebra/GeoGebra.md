---
title: GeoGebra input
summary: Linking a GeoGebra applet to STACK inputs via the [[geogebra]] block — set/watch/remember, the strict naming conventions, the float/string gotchas, and student constructions marked in the PRT.
covers: [block:geogebra, input-type:geogebra, maxima:ntupleify]
source: on-demand/Specialist_tools/GeoGebra/GeoGebra.md + Question_block.md; "Constructions" measured 2026-11-22 (log of that day)
---

# GeoGebra input — cheat sheet

Embed a GeoGebra applet and link its objects to STACK inputs. **Do NOT use an HTML-aware editor** (turn Moodle's editor off, edit raw HTML) — it breaks the block. GeoGebra's licence differs from STACK's (free for non-commercial use only; your responsibility).

```
[[geogebra set="c,m" watch="ans1" remember="A,B"]]
params["material_id"]="anr6ujyf";   /* the id from the applet URL */
[[/geogebra]]
```

## The three sub-tags
- **`set="..."`** — push STACK-computed values INTO the applet on load. Only points/values; **angles can't be set — set points instead**.
- **`watch="..."`** — a STACK input LISTENS to an applet object. Points → **algebraic input, floats allowed** (access as `A[1]`, `A[2]`); numbers/angles → algebraic or numerical, **floats allowed** (angles in radians).
- **`remember="..."`** — save/restore applet state across reloads. **Requires a string input literally named `remember`**, model answer `""`, extra option `hideanswer`; its values are NOT available to the PRT.

## Silent-failure gotchas
- **Strict naming, unchecked**: names must match in STACK and GeoGebra (no checking — a mismatch silently *creates* the object in GeoGebra). **Values lowercase; Points Uppercase**; a point is a **list** in STACK (`D:[2,3]`). An Uppercase *number* in `set` fails: `R:3` with `set="R"` gives "found R evaluates to 3 where an array was expected" (`R` is fine in Maxima; pass a lowercase copy). Angles: lowercase Latin names (not Greek unicode), in radians — for a visible Greek angle, keep a parallel hidden Latin variable to watch.
- **Set "Forbid floats" = No** on any input fed by GeoGebra (it returns floats), and grade with a **numerical test** (`ATNumAbsolute(ans1*m, -1, 0.1)`), not exact AlgEquiv.
- Coordinates: use `ntupleify(ans1)` so a student typing `(2,3)` (an `ntuple`) matches the list — see [Maxima_background](../../CAS/Maxima_background.md#sets-lists-sequences-n-tuples).
- **A watched point sends only `[x, y]`**, also in the 3D app (`params["appName"]="3d"` works): for z, watch a lowercase number (`zp = z(P)`).

## `set` double-underscore keywords
`A__fixed` (unmovable), `A__preserve` (keep GeoGebra's definition — e.g. keep a point on its circle / a slider in range), `a__hide`/`a__show`, `A__novalue` (hide/show only, don't set). Combine freely (`A__hide__fixed`); order irrelevant.

Sizing: block header `width`/`height`/`aspect-ratio` (iframe) vs `params["width"]`/`params["height"]` (applet section); default `500px×400px`. Note GeoGebra booleans arrive as `0`/`1`, not true/false.

## Constructions: the student uses GeoGebra's tools, the PRT marks the result
Measured 2026-11-22 with real clicks in a browser on the STACK-API 2026062900, not on Moodle; worked example `examples/geogebra_construct_a_diameter.xml` (an earlier version: one segment read by a listener; the list pattern below is the tested replacement).
- **Tools**: `params["showToolBar"]=true; params["customToolBar"]="0 | 1 | 15 | 8 | 5";` (one button per id), or the toolbar saved in the applet file. Ids: 0 Move, 1 Point, 2 Line, 4 Perpendicular line, 5 Intersect, 8 Perpendicular bisector, 9 Angle bisector, 10 Circle with centre through point, 15 Segment, 19 Midpoint or centre (leave out what would give the answer away). STACK hides the toolbar by default. Choosing a tool shows a help tip at the bottom left for a few seconds; clicks there don't reach the drawing.
- **Where the applet comes from**: a published `material_id` (the documented way); or the .ggb file itself, `params["ggbBase64"]="…"; delete params["material_id"];` (works; a file built by commands is saved with `api.getBase64()`); or nothing, `delete params["material_id"];` alone, an empty GeoGebra the code draws in. The program itself always loads from www.geogebra.org.
- **The answer: every object of one kind, as a list** (the tested pattern; 6 questions, real clicks). The file (or the code) holds only what is given. In `appletOnLoad`, every 0.4 s (`setInterval`) list `api.getAllObjectNames("circle"|"line"|"segment"|"point")` minus those present at load, describe each with numbers from `api.getValue("x(Center(c))")`, `"Radius(c)"`, `"x(ClosestPoint(g, (0, 0)) + UnitVector(g))"`, `"x(Point(s, 1))"`… (getValue evaluates expressions: no helper objects) with `toFixed(6)` (STACK misreads `1e-7`), add `built`, and write `[[...],[...]]` into the hidden input only when it changed, then `dispatchEvent(new Event("change"))`. Get the input with a lowercase name in `watch="..."` that is NOT an object of the file (`document.getElementById(watchvar<name>)`): STACK never writes into it. This one loop catches new objects, deletions, Undo and drags; "the last object drawn" fails when a helper follows the answer or the answer is deleted. NOT `Point(line, 0)` (at infinity: `[null,null]`).
- **The PRT on the list**: right answer in the question variables; in the feedback variables `n:length(L)`, `errs:makelist(..., i, 1, n)`, `best:lmin(errs)`, closest `ib:lmin(makelist(if errs[i]=best then i else n+1, i, 1, n))` (NOT `sort`: Maxima doesn't order nested lists by their first number), guards for n = 0; nodes: n > 0, n <= maxc (against guessing), NumAbsolute(best, 0, ~0.02 per distance summed), built (AlgEquiv to 1; inside `if`, compare `> 0.5`: `1.0 = 1` is false). No `[[elif]]` in castext: nest `[[if]]`. Test inputs: lists written out (no makelist/append).
- **Read, don't redefine**: redefining an object of the file inside the code (`P1 = Point(…)`) left the toolbar stuck after the first answer.
- **A watched object is copied only once it changes** from its value when STACK bound it; a value that stays at its start never reaches the input.
- **After Check the page reloads**: the student's objects are gone; redraw them from the saved input (`JSON.parse(input.value)`) with **Uppercase** names (`Saved1 = (x, y)`: a lowercase name makes a vector), and keep their saved built flag.
- **Files and view**: save a .ggb with the Graphics view only (`api.setPerspective("G")`; the Algebra view shows every value). Leave room in the view for the whole construction (two circles of radius AB meet far above and below AB). `TriangleCenter` and other "discrete" commands load lazily (`getValue` can fail before first use).
- **Unlocking tools**: `api.setCustomToolBar("0 | 1 | 19")` while the question runs adds a tool (tested: a midpoint constructed by compass unlocks Midpoint; it stays unlocked after Check since the saved points are redrawn). The check runs in the browser: a nudge, the PRT still marks.
- **How an object was made**: `api.getCommandString(name, false)` gives e.g. `Intersect[k, g, 1]` or `Point[k]` (placed by hand on k). A watched flag built from it lets the PRT tell constructed from placed by eye. It is sent by the browser, so use it for part of the mark only.
- **Checks**: the STACK-API runs qtests with typed values; nothing runs the applet's code, and STACKER's preview can't show GeoGebra. So tell the person: the marking is checked, the applet is not — try it in Moodle (draw, Check, reload) before using it. In STACK the GeoGebra frame is not sandboxed (STACK marks it as an exception).
