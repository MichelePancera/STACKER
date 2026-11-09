How one answer box is graded:

CHECK: <the STACK answer test and its options (`AlgEquiv`, `NumRelative 0.01`, `FacForm x`), or `flag`>
FEEDBACKVARIABLES:
<Maxima: only with `CHECK: flag`, a FOLLOW flag or a mistake's flag>
FOLLOW: <a flag, only for follow-through>
ALSO RIGHT:
<other correct answers, one per line, as recipes in the question's variables>
FORBID: <CAS functions the student may not type, comma-separated>

- Code builds the PRT in one shape: is the answer right; then, with
  FOLLOW, is it right from the student's own earlier answer (full marks);
  then one node per named mistake, with its score; anything else scores 0.
  You say only how "right" is checked, and the flags.
- CHECK: the STACK answer test that does exactly the check, with its
  options. For follow-through, a property (up to a scalar multiple,
  membership) or checks combined: `CHECK: flag`, with FEEDBACKVARIABLES
  defining `ok`, true exactly when the answer is right. Which one, and the
  flags: the Grading_recipes sheet; don't derive your own.
- Grade by property where you can (up to a scalar multiple, membership of
  a plane), not by match with one model answer.
- A mistake is caught by value (by the same test, when CHECK is a
  numerical test). To catch it by a property instead, define the flag
  `is_m1_1`, named after the mistake, in FEEDBACKVARIABLES.
- Follow-through: a later answer that is wrong but right from the
  student's own earlier answer scores 1. Name its flag in FOLLOW, defined
  from the earlier input (`ans1`), never from its model answer.
- Numbers the student types, graded by a property: the
  Genuine_numbers_and_zero sheet's block. Never `constantp`, `radcan`
  alone or a float tolerance.
- An integer answer: `AlgEquiv`, by value; `EqualComAss` marks `+4` wrong.
- An antiderivative: the model answer has its `+c`.
- ALSO RIGHT: one or two correct answers written unusually (rearranged,
  factored, scaled, another point), each right on every draw. A recipe
  needing arithmetic is wrapped in `ev(..., simp)`: test cases run with
  `simp:false`. Leave it out if no other form is correct.
- FORBID: when the student must compute by hand, the CAS function that
  would do it (diff, int, factor, solve, expand).
- On a failure, change only what it needs.
