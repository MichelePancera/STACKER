- To forbid a CAS function in an input: `FORBIDWORDS: diff`.
- `SHOWVALIDATION: 0` (in the input's options, not its choice list) on
  radio, checkbox and dropdown inputs (it would echo the option's internal
  value, not its label) and on any input with no parsing
  ambiguity (a single plain non-negative integer). Leave it on wherever the
  parsed form could surprise: fractions, negatives, surds, implicit
  multiplication.
- A single number is a `numerical` input, not `algebraic`.
- A decimal answer needs `FORBIDFLOAT: 0`.
- A question-variable name is forbidden as student input; add it to
  `ALLOWWORDS` if the student must type it.
