---
title: Dynamic blocks (reveal, hint, adapt, javascript, ...)
summary: Show/hide-on-interaction blocks and JS integration — including the reveal-matches-numbered-value trap for MCQ, and a hidden box needing allowempty.
covers: [block:reveal, block:hint, block:adapt, block:adaptbutton, block:adaptauto,
         block:javascript, block:jsstring, block:jsxgraph]
source: on-demand/Authoring/Question_blocks/Dynamic_blocks.md
---

# Dynamic blocks — cheat sheet

**Security note (exams): the contents of all reveal/adapt blocks are IN the page** — hidden only by JavaScript, so a student can inspect the source and read every branch. Fine formatively; risky in online exams.

## `[[reveal input="ans1" value="true"]]...[[/reveal]]`
Shows content on a **single direct string match** of an input's value. No `else` clause. Best with true/false or MCQ inputs.
- **Trap: with an MCQ input, match the NUMBERED value, not the CAS value** — `value="5"`, not `value="X"`. The reveal runs client-side where options are just numbered; the number→Maxima mapping happens server-side. (Common idiom: reveal an "Other" algebraic input when a radio option is chosen.)
- **Trap: a box inside a reveal is blank whenever it stays hidden, and a PRT on a blank box is never traversed** — so a variant that rightly hides the box can never reach full marks, and its test case gets a null result. Give the box the `allowempty` option ([Input options](../Inputs/Input_options.md)) and make its model answer `EMPTYANSWER` on the variants that hide it (`ta2: if n = 2 then r else EMPTYANSWER`): the PRT then runs, and `EMPTYANSWER` matches `EMPTYANSWER`. (Checked on STACK 4.13.) STACK's own reveal example instead gives the hidden boxes' PRTs weight 0, which only works when the same boxes are hidden on every variant.

## `[[hint title="button text"]]...[[/hint]]`
Show/hide behind a button; nestable; styled in a `stack-hint-content` div.

## Adapt blocks
`[[adapt id='1']]...[[/adapt]]` sections toggled by a button or automatically:
- **`[[adaptbutton title='...' show_ids='3;4' hide_ids='1' save_state='ans1'/]]`** — on click, shows/hides the listed adapt ids (semicolon-separated) and records the action in the `save_state` input. Self-closing.
- **`[[adaptauto show_ids='2' hide_ids='1' delay='3000'/]]`** — fires on page load (optional `delay` in ms). Put in a true/false feedback node to reveal feedback. Each adapt block needs a unique id; `hidden='true'` starts it hidden.

## JavaScript integration
- **`[[javascript input-ref-ans1="ans1ref"]]...[[/javascript]]`** — hidden iframe with STACK-JS imported. `input-ref-...` rewrites the code (wraps it in a function, lifts `import`s out — unaware of comments); skip the attribute and use STACK-JS directly if that breaks your logic.
- **`[[jsstring]]{@...@}[[/jsstring]]`** — evaluate CASText and escape it as a JS string literal (e.g. JSXGraph labels). NOT a Maxima→JS converter (won't turn `x^2` into `x**2`).
- **`[[jsxgraph]]`**, **`[[geogebra]]`**, **`[[parsons]]`** — see their [JSXGraph](../../Specialist_tools/JSXGraph/index.md) / [GeoGebra](../../Specialist_tools/GeoGebra/index.md) / [Parsons](../../Specialist_tools/Drag_and_drop/Parsons.md) docs.
