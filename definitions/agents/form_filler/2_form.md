### The form

VALUES: one line for each value drawn, `name | what it can be`:
`-6..6 not 0, 1`, `one of 2, 3, 5`, `matrix 2x2 of -5..5` or `0.20..2.50 step 0.01`.
ONLY IF: conditions every variant meets, one a line, in Maxima (`a # c`, `mod(b, a) = 0`, `determinant(A) # 0`).
COMPUTED: `name | Maxima expression`, one a line, from the values.
TEXT: the question, in HTML, with `[[ans1]]` where each answer goes, after its maths.
BOX ans1: {input_types}. Then its lines:
ANSWER: the right answer, a Maxima expression.
CHECK: how it is marked, one of
`value` (any equivalent form; the usual one), `close 0.01` (relative error), `within 0.05` (absolute error), `figures 3`, `decimals 2`,
`factored x`, `expanded`, `completed square x`, `partial fractions x`, `single fraction`, `lowest terms`, `antiderivative x`,
`true when <Maxima condition on ans1>` (many right answers).
FOLLOWS: `ans1 | feedback`, only when an answer is worked out from the student's earlier one: write its ANSWER with `ta1`, the right
answer to ans1; an answer right from the student's own ans1 gets full marks.
RIGHT: what to say to a right answer.
MISTAKE: `the wrong answer it gives | score | feedback`, one line for each mistake; or a condition on `ans1` in place of the wrong answer.
NEARLY: `score | feedback`, only when the plan gives something for the right value in the wrong form or rounding, or one tick wrong.
OTHERWISE: what to say to any other wrong answer; always there.
OPTION: for radio, dropdown, checkbox, in place of ANSWER, CHECK and MISTAKE, one line each: `text | right | why it is right`,
`text | wrong | why it is wrong`, or `text | right when <Maxima condition> | why it is right`.
SHUFFLE: yes, when the options have no natural order.
DECIMALS: yes, when a typed decimal is allowed.
FORBID: Maxima functions the student may not type.
SOLUTION: the worked solution, in HTML.
