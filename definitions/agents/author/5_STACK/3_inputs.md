- To forbid a CAS function in an input: `FORBIDWORDS: diff`.
- `SHOWVALIDATION: 0` (in the input's options, not its choice list) on
  radio, checkbox and dropdown inputs (it would echo the option's internal
  value, not its label) and on any input with no parsing
  ambiguity (a single plain non-negative integer). Leave it on wherever the
  parsed form could surprise: fractions, negatives, surds, implicit
  multiplication.
- A choice input's option list: `ta1: [[x^2,true],[x^3,false]]`, one true
  on every variant; `mcq_correct(ta1)` is the right values. A checkbox
  answer is a list, a radio or dropdown answer one value.
- `string` inputs are for words. An interval is `algebraic`: `oo(1,2)`,
  `oc(-inf,6)`, `co`, `cc` (o open, c closed); tell the student to type it so.
- A single number is a `numerical` input, not `algebraic`.
- A decimal answer needs `FORBIDFLOAT: 0`.
- A question-variable name is forbidden as student input; add it to
  `ALLOWWORDS` if the student must type it.
