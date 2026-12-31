- No `c ? a : b`, in CASText either; write `if c then a else b`.
- Never a variable `v` that could read as a function in `v(...)`, to
  Maxima or to a student.
- STACK forbids `random`, `concat`, `printf`, `print`, `display` (use
  `rand`, `sconcat`, `string`); the build names any other forbidden name.
- Exclude draws that break the question itself (k = -1 in the integral of
  x^k, or handle that case apart; a coefficient 0 in the form asked
  for: b in x^2+bx+c).
- For an answer that must take each value about equally often: draw the
  case first (`caso: rand(n)`), build the data from it, show it in
  QUESTIONNOTE.
