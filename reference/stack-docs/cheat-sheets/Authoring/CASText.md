---
title: CASText (CAS-enabled text)
summary: The {@ @} / {# #} display syntax, input/validation/feedback tags, specific vs general feedback, and castext() generating functions.
covers: [maxima:castext, maxima:stack_disp_comma_separate]
source: on-demand/Authoring/CASText.md
---

# CASText — cheat sheet

HTML with embedded LaTeX and CAS commands, evaluated before display. Used by question text, feedback, general feedback, question note, etc. Only simple LaTeX is supported (rendered client-side by MathJax; STACK doesn't process LaTeX itself).

## Display syntax
- `\( ... \)` inline maths, `\[ ... \]` displayed. **`$...$` / `$$...$$` are NOT supported.**
- **`{@ expr @}`** → CAS result as **LaTeX** (inline by default; wrap in `\[ ... \]` for displayed). The outer `{}` stay to keep it one LaTeX group. Multiple allowed in one equation: `\[ \frac{@p@}{@q@} \]` (but often better to compute `p/q` in the CAS).
- **`{# expr #}`** → CAS result as raw **Maxima** (a value to type/copy, e.g. a syntax hint).
- For a string `x`: `{@x@}` prints it *without* quotes/maths-env; `{#x#}` prints it *with* quotes.
- `{@stack_disp_comma_separate(list)@}` → comma-separated values without list braces.

## Currency
`$` collides with (unsupported) maths delimiters — **escape currency as `\$`** or CASText validation fails.

## Comments (both traps hit for real, 2026-08-26)
- **`/* … */` is not a comment in CASText.** Anywhere in question text — including inside the JavaScript of a `[[jsxgraph]]` block — it makes STACK refuse to run the question tests ("uses /*...*/ style comments … no longer supported"). Use `//` inside JS, `<!-- -->` for HTML, or a `[[comment]]` block. (`/* */` is fine in the question *variables*, which are Maxima.)
- **A literal `{@…@}` or `{#…#}` inside ANY comment is still evaluated** — an HTML `<!-- -->` or a JS `//` comment doesn't hide it; the build fails with a Maxima parse error (`received "."`). Describe the tag in words instead of writing it.

## Question text tags
- **`[[input:ans1]]`** places the input; **`[[validation:ans1]]`** its validation position (required, even if hidden). **Deleting these tags deletes the input/PRT — and its work.**
- **`[[feedback:prt1]]`** places PRT feedback. In the question text or in **Specific feedback**, it follows the same quiz review option ("Specific feedback"), so students see it at the same times either way (STACK's `renderer.php`). The choice is layout: in the question text each part's feedback sits next to its box; in Specific feedback it all comes at the end.
- **Never write `[` right before `[[`**: `\[[[input:ans1]]\]` or `[[[validation:ans1]]` prints the tag as text, the box is gone, and no error or test says so (checked on 4.13 and 4.15, 2026-12-29). Put a space: `\[ [[input:ans1]] \]`.
- **Never put feedback tags inside LaTeX equations.** Tags must differ by more than case (some databases aren't case-sensitive) — avoid `ans_m` vs `ans_M`.

## Feedback fields (what may depend on what)
- **Specific feedback** — may use question variables and PRTs, but NOT inputs directly.
- **General feedback / worked solution** — same for all students; may use QV only, NOT inputs, NO PRT tags (deliberate separation of model-solution from response-driven feedback). From STACK 4.15.0 Moodle refuses to save or import a `[[feedback:...]]` or `[[validation:...]]` tag here, in the question note or in the question description.
- **Question description** — teacher-only, dashboard only; can hold `[[todo]]` blocks.

## castext() generating functions
Define reusable parametrised CASText in the question variables:
```
explanation(x,y):=castext("Substituting {@x@} into the expression gives {@y@}.");
```
then `{@explanation(a,b)@}` anywhere. Argument must be a **single static string** (not a variable). Join two with `castext_concat()`.
