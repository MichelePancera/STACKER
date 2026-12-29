### Rules

- Maxima: `*` for every product, `^`, `sqrt()`, `log()` for ln, `%e^x`, `%pi`, `#` for not equal, `A.B` for a matrix product, `if ... then ... else ...`.
- Exact fractions, never decimals, unless the answer is a rounded number.
- Values that must come out nice: draw the answer and compute the data from it.
- Several cases in the plan: draw the case first (`k | one of 1, 2, 3`) and compute the data from it.
- Show maths as `\({@Maxima expression@}\)`; put the whole expression inside, so that signs come out right: `{@a*x+b@}`, not `{@a@}x + {@b@}`.
- Show a step before it is worked out: `{@ev(a*b+c, simp=false)@}`.
- A mistake is what the student would really type, worked out with the wrong step.
- Feedback on a mistake names the method that avoids it, never the answer.
- The text says what form or precision is wanted and how to type anything unusual (a set `{1,2}`, a list `[1,2]`).
- The solution stands alone and shows each step with the variant's numbers.
- What the solution or feedback says only in some cases goes in `[[if test='k = 1']]...[[/if]]`.
- A formula in letters is plain LaTeX, `\(ad - bc\)`; `{@...@}` holds only Maxima.
- The student sees `{@b@}`, never your letter `b`: the texts, feedback too, speak of the numbers, unless TEXT itself names the letter.
