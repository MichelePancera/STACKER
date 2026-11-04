- An EXPECT you write is an outcome you are sure of; if you doubt the grading
  accepts a correct form, fix the grading, not the case.
- A recipe needing arithmetic to resolve (a round, a division, expand) is wrapped
  in `ev(..., simp)`, since qtests run with `simp:false`:
  `ev(round(ta1*10^d)/10^d, simp)`.
- A value the input must reject (a decimal where floats are forbidden):
  set the restriction on the input first; its test is then
  `EXPECT <prt>: NULL`. Check the restriction is really in your fields:
  an input you left unrestricted accepts the value, which then reaches a
  branch like any other answer.
- Every expected outcome must hold for every draw. A wrong value must be
  wrong for all of them (`ta1+1`; not `-n^2` when n can be 0); if the
  branch a value reaches depends on the draw, choose another value.
