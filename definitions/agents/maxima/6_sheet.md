The question's sheet, when the build asks for it instead of the core:

PARAMETERS:
<one line per value drawn at random: `name | integer LO..HI, not V, W | what it is`, `name | one of [v1, v2, ...] | what it is`, or `name | drawn <Maxima with rand> | what it is`>
CONDITIONS:
<one line per condition every draw meets, a Maxima comparison in the parameters: `a*c # 0 | why`; `(none)` if none>
VALUES:
<one line per value computed from the parameters: `name | Maxima expression | what it is`; `(none)` if none>
ANSWERS:
<one line per answer box, in the order the question asks them: `ans1 | type | the model answer, a Maxima expression | what it is`>
MISTAKES:
<one line per mistake the plan names: `m1_1 | ans1 | score | the wrong answer, a Maxima expression | what the student did`; `(none)` if none>

- Only what is drawn is a parameter; what is computed from it is a value.
- Code writes the draws and computes the sheet on every draw meeting the conditions; what goes wrong on one comes back with its values.
- A condition keeps out what breaks the question: a zero divisor, a vanishing coefficient, a degenerate case, a mistake equal to the answer.
- Several cases the plan wants (two solutions, one, none): a parameter `caso | one of [0, 1, 2]`, and conditions like `if caso = 0 then b > 0 else true`.
