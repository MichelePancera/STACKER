---
title: Inclusions (sharing code between questions)
summary: stack_include / stack_include_contrib for CAS libraries, the include block for CASText, and the caching + forbidden-words consequences.
covers: [maxima:stack_include, maxima:stack_include_contrib]
source: on-demand/Authoring/Inclusions.md
---

# Inclusions — cheat sheet

Share code/text between questions. Advanced — it's in tension with the self-contained "future-proof" principle. Inclusions-within-inclusions are NOT supported.

## Silent-failure gotchas
- **Included content is CACHED at compile time, not fetched live.** Compilation happens on first use after saving / cache purge. **Updating the external library does NOT update existing questions** — you must re-save or purge caches. Export saves only the *source address*, so it only works if that address is reachable where it's imported.
- **Every identifier bound in included CAS code becomes a forbidden word for students** — so a name in shared library code can silently block a student's answer in an *unrelated* question. Choose library identifiers carefully.
- No tree-shaking: an unused massive library still loads fully into the CAS (slow).

## CAS-logic inclusion
`stack_include("http://.../file.txt")` — argument must be a **raw URL string**, not a variable holding one. No evaluation flags. Behaves as if the code were typed at that spot (an `if` around it decides only whether it *runs*, not whether it's loaded).
- `stack_include_contrib("validators.mac")` — shorthand prepending the STACK contrib-folder GitHub raw URL: the server fetches the file when it compiles the question. External validators should be named `validator_...`.
- `stack_include("contribl://matchlib.mac")` loads the server's own copy instead. STACK's docs advise it for local development only; **this project's rule is the local form** (a server that can't reach GitHub fails the network one, as a local Moodle did in 2026-07), and the build rewrites `stack_include_contrib` to it.
- **Sandbox**: `stack_include()` has no Maxima equivalent — you must do the inclusion manually to debug. `stack_include_contrib()` loads from local STACK files (keep them fresh).

## Text inclusion
`[[include src="http://.../myplot.txt"/]]` drops CASText at that location (common for shared JSXGraph/GeoGebra plotting logic — set the parameter variables first with `[[define]]`). The include assumes the same format as its context — have the included content declare its own with `[[moodleformat]]`/`[[htmlformat]]`/`[[markdownformat]]`.
