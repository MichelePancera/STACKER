---
title: Static blocks (comment, todo, debug, template, quid, ...)
summary: Non-dynamic CASText blocks — authoring aids (comment/todo/debug), format switches, templates, unique ids, entity escaping.
covers: [block:comment, block:todo, block:debug, block:template, block:quid,
         block:entityescape, block:jsstring, block:textdownload, block:include]
source: on-demand/Authoring/Question_blocks/Static_blocks.md
---

# Static blocks — cheat sheet

## Authoring aids (never leave in a live question)
- **`[[debug /]]`** — dumps every session variable in a table. **Remove before publishing.** Complex strings with line breaks can break the markdown table.
- **`[[comment]]...[[/comment]]`** — hidden from students; contents can be *anything* (since 4.4, needn't be valid CASText) — use for commenting-out unfinished work. **It is the only comment CASText respects:** `/* */` in question text is rejected at test time, and a literal `{@…@}`/`{#…#}` inside an HTML `<!-- -->` or JS `//` comment is still evaluated (see `Authoring/CASText.md`, "Comments").
- **`[[todo tags="..."]]...[[/todo]]`** — hidden from students, but **flags an error in the bulk tester** (not in the editing form) so it's findable via the STACK question dashboard. Contents must be valid CASText — wrap invalid content in `[[escape]]...[[/escape]]`. Rendered as `<!--- stack_todo --->`.

## Format & display
- **`[[moodleformat]]` / `[[markdownformat]]` / `[[htmlformat]]`** — mix a different format inside CASText for that portion (all render down to HTML).
- **`[[entityescape]]...[[/entityescape]]`** — auto-convert HTML-sensitive characters to entities (e.g. showing sample code with `<`).

## Structure & scripting
- **`[[quid id="target"/]]`** — prepends a question-usage-unique prefix to an id, so hard-coded ids (e.g. for JS/JSXGraph targets) don't collide when questions are copied onto one page. Use it wherever you'd otherwise hard-code an element id.
- **`[[template name="foobar"]]...[[/template]]`** — reusable/overridable CASText (templates are functions with CASText values; no arguments — values come from surrounding scope). Empty form `[[template name="foobar"/]]` outputs it; `mode="ignore missing"` suppresses the undefined warning; `mode="default"` (for libraries) supplies an overridable default. **To use one in both question text and PRT feedback, define it in the question variables** (feedback is a different scope).
- **`[[textdownload]]`** — build a downloadable text file from CASText (serving randomised data).
- **`[[include]]`** — pull content from a URL; not for novices (maintenance/shareability cost) — see [Inclusions](../Inclusions.md).
- **`[[lang code='fi']]...[[/lang]]`** — per-language output — see [Languages](../Languages.md).
