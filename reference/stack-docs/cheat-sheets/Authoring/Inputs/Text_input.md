---
title: Text-based inputs (string / freetext / JSON / notes)
summary: Inputs that stay strings — never parsed to Maxima expressions — plus the notes input that PRTs never see.
covers: [input-type:string, input-type:freetext, input-type:json, input-type:notes]
source: on-demand/Authoring/Inputs/Text_input.md
---

# Text-based inputs — cheat sheet

For text rather than interpreted maths, and for storing block state (Parsons/JSXGraph/GeoGebra emit JSON that must live in an input). All of these hold **strings** — the answer is a Maxima string, always.

## Silent-failure gotchas
- **A string is a string forever** — there is NO way to parse it back into a Maxima expression, so no algebraic-equivalence check is ever possible. Only string tests (exact match, regexp, Levenshtein, ...) apply.
- **STACK HTML-sanitises student strings**: a `<` inside a string can arrive in Maxima as the entity `&lt;`, so `"a<b"` becomes `"a&lt;b"`. When a string match "should" pass but doesn't, check the testing page for the *actual* compared value and rebuild the teacher answer to match.
- **Freetext defaults to `manualgraded:true` → the whole question becomes manual-grade.** Part of a freetext answer can instead be routed to an auto-graded input via `[[extractor]]` blocks — see [Free-text input](../../Specialist_tools/Free_text_input/index.md).
- **The Notes input is ALWAYS "invalid" by design, so any PRT depending on it never runs.** It's for surveys / working-out / semi-automatic marking only. A teacher answer is still required (use `""`); it's ignored.

## The types
| Type | Returns | Empty (with `allowempty`) |
|---|---|---|
| String | Maxima string | `""` |
| Freetext (textarea) | Maxima string | `""`; `align`/`monospace` extra options apply |
| JSON | string (+ teacher pretty-print view) | — use `stackjson_parse` + `stackmap_get` to read parts |
| Notes | string, always invalid | — |

Prefer the dedicated JSON / GeoGebra / Parsons inputs over a raw string input when linking to those blocks — same storage, but the type is declared.
