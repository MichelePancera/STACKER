The question variables, and what the answers and mistakes are:

QUESTIONVARIABLES:
<one line per variable: `name | Maxima expression | what it is`>
ANSWERS:
<one line per answer box, in the order the question asks them: `ans1 | type | ta1 | what it is, in a few words`>
MISTAKES:
<one line per mistake the plan names: `m1_1 | ans1 | score | what the student did`; `(none)` if none>
DEVIATIONS:
<only if you deviated from the plan: which section, what changed, why>

- `taN` is the model answer of `ansN`; `mN_k` is the k-th mistake on it,
  defined as the wrong answer itself, in the question's variables.
- type is one of {input_types}. A plan that needs another answer box
  (units, Parsons, a drawing, free text): reply only
  `UNSUPPORTED: <what it needs>`.
- A choice box's model answer is its options, `[[value, true|false,
  "display"], ...]`: values fixed keys (1, 2, 3), what varies in the
  display (LaTeX doubles each backslash); its mistakes are wrong options'
  values.
- A mistake's score is the plan's, below 1; 0 when it names none.
- Every mistake differs from its model answer on every draw: exclude the
  draws where they coincide.
- Exclude draws that break the question (a vanishing leading coefficient;
  k = -1 in the integral of x^k).
- An answer that must take each value about equally often: draw the case
  first (`caso: rand(n)`) and build the data from it.
- Define every expression the student will see as its own variable, once,
  in the form it must print: `x-{@r@}` shows "x - -3", a variable
  `p | x-r` shows right.
- GOAL and STRUCTURE, and any section marked non-negotiable: deviate only
  if following it is impossible, and say so in DEVIATIONS.
- On a failure, change only what it needs, and keep every name the text
  already uses.
- A student who solved the first variant and disagrees with your model
  answer: reply only `KEEP` if yours is right, otherwise the core, fixed.
