- Every input, dropdowns and notes included, has its three tags together
  where its part is asked: `[[input:ansN]] [[validation:ansN]]
  [[feedback:prt_ansN]]`, the PRT named `prt_` + that input's exact name.
  Inputs sharing one PRT: its feedback tag once, after the last of them.
  Moodle rejects an input without its validation tag. The feedback tag
  stays there, not in `<specificfeedback>` (a bank wanting it at the end
  gets it moved on saving), and never inside a hidden element.
- Define each displayed expression once in QUESTIONVARIABLES and show it
  as `{@p@}`, in the text and the solution alike; never assemble signs or
  coefficients by hand: `x-{@r@}` shows "x - -3" when r is negative.
- Text that differs by case: `[[if test="c"]]...[[elif test="d"]]...
  [[else]]...[[/if]]` (only `test` is Maxima; the inside is static markup),
  never Maxima strings holding HTML or LaTeX.
- `/* */` comments only in Maxima fields, never in CASText or a
  `[[jsxgraph]]`'s JavaScript.
- A graph only to read is `{@plot(...)@}`.
- `{#expr#}` injects raw Maxima source, which `[[jsxgraph]]` and
  `[[parsons]]` blocks take; `{@expr@}` displays it.
- QUESTIONNOTE shows the randomised values that distinguish variants:
  variants with equal notes count as one.
- In the worked solution, `{@a*b@}` displays only the product, not the
  working.
