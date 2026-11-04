---
title: JSXGraph binding & reacting to feedback
summary: Storing interactive-graph state in an input (convenience binders + custom_bind), parsing JSON in Maxima, and never grading in the browser.
covers: [maxima:bind_point, maxima:custom_bind, maxima:stackjson_parse, maxima:stackmap_get, maxima:stack_js, maxima:define_group]
source: on-demand/Specialist_tools/JSXGraph/{Binding,Advanced_JSXGraph,Update_with_PRTs}.md
---

# JSXGraph binding — cheat sheet

The author's core job: **store the graph's state in an input** so it survives page reloads, and expose it to the PRT. Pattern: (1) load state or default, (2) draw from state, (3) attach listeners that write changes back to the input.

## Convenience binders (state stored as raw values)
Bind primitives directly to an input (allow floats):
- **`stack_jxg.bind_point(ref, p)`** → list `[x,y]`; **`bind_slider(ref, s)`** → float (call `board.update()` after). Pairs: `bind_point_dual` / `bind_point_relative` / `bind_point_direction`. `bind_list_of(ref, list)` → one input for many points/sliders (size/order fixed across reloads).
- **`stack_jxg.define_group([pA,pB,...])`** — touching any one marks all as touched (so partial answers still register). `starts_moved(obj)` — mark touched from the start.

## Manual state (string input + JSON)
Store richer state as a JSON string in a **string input** (hidden, no PRT, `hideanswer`, must-verify off). Write back on change and **dispatch a `change` event** so STACK notices:
```
stateInput.value = JSON.stringify(newState);
stateInput.dispatchEvent(new Event('change'));
```
Parse it in Maxima (no native maps): `stackjson_parse(s)` → stack-map, `stackmap_get(m,"x")`, `stackmap_set(m,"z",v)`, `stackjson_stringify(m)`.

## custom_bind (non-point/slider objects)
`stack_jxg.custom_bind(ref, serialiser, deserialiser, [objects])`:
- **serialiser()** → state string; **deserialiser(str)** → mutate the graph to match (on load / two-way). For dynamically created objects, `stack_jxg.register_object(ref, obj, serialiser)` (no un-register — extras drop on refresh). **Always build the default state BEFORE calling the bind function** (it reads and deserialises the input's current value on top).

## Two rules that bite
- **Never compute anything grading-related in the browser** — a student can read/edit the serialised state. Serialise generously (extra angles etc. to save Maxima work) but grade only from geometry on the CAS side.
- **Reacting to PRT feedback**: JSXGraph is in an IFRAME and can't read the STACK DOM directly. Put an empty `<span id="feedback-1">` in a PRT node's feedback, then in the block `stack_js.get_content('feedback-1').then((c)=>{ if(c!==null){ ... } })` (async → always `.then`). Use `[[quid]]` for the id.
