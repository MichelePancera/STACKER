- No `c ? a : b`; write `if c then a else b`.
- Never a variable `v` that could read as a function in `v(...)`, to
  Maxima or to a student.
- STACK forbids `random`, `concat`, `printf`, `print`, `display` (use
  `rand`, `sconcat`, `string`); the build names any other forbidden name.
