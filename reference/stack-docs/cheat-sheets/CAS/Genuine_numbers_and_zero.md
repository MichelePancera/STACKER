---
title: Genuine numbers and exact zero — checking numbers a student types
summary: How to grade a cell the student fills with a number (a vector component, a matrix entry, a coefficient) when the PRT tests a property (non-zero, eigenvector, parallel, rank): forbid inf/und at the input, then the shared numcheck block (real_number_p, exactly_zero_p, equal_p, zero_vector_p, parallel_p, exact_rank). Never constantp, radcan alone or a float tolerance. Battery-tested against the STACK-API 2026-10-06.
covers: [concept:numeric-entry, concept:zero-vector, concept:parallel-vectors, concept:rank, concept:counterexample,
         concept:grading, input-type:matrix, maxima:constantp, maxima:radcan, maxima:rank]
source: synthesised (Bottacin U16 bank review + a 3-design judged battery on the STACK-API, 2026-10-06 — see PROJECT_LOG.md); the block and its test battery live in bank_tools/numcheck/
---

# Genuine numbers and exact zero — cheat sheet

**The traps (all silent: the question still validates, a wrong answer just scores 1):**
- **`constantp` accepts `inf`, `minf`, `und`, `ind`, `true`, sets and lists.** `rank()` then treats `inf` as a non-zero symbol: a vector with `inf` in it passes as a valid counterexample or eigenvector.
- **STACK simplifies `inf-inf` and `0*inf` to `0`, and `inf/inf` to `1`, before any feedback variable runs.** No PRT code can see them; only the input's `forbidwords` (which reads the raw string) stops them.
- **`radcan`/`ratsimp` miss disguised zeros**: `sin(1)^2+cos(1)^2-1`, `sqrt(3+2*sqrt(2))-1-sqrt(2)`, `atan(1)-%pi/4`. A zero vector written that way passes "non-zero", and a correct answer written that way fails.
- **A fixed float tolerance (`abs(float(t)) < 10^-9`) is wrong both ways**: `1/10^10` becomes zero, a correct vector scaled by `%pi/10^6` becomes an eigenvector, and `float()` overflows on `10^400`.
- `ratnump`/`integerp` test the *form*, not the value: `4/2` is fine, `sqrt(4)` is not an integer to `integerp`.

## Recipe

1. On **every input whose cells feed these checks**: `<forbidwords>inf,minf,infinity,und,ind</forbidwords>` (merge with any you already have). Keep `forbidfloat` as it is.
2. Paste the block below **once, unchanged, into QUESTIONVARIABLES**. All its names are `nc_*` or `*_p`, so no student answer becomes ungradable.
3. In the PRT, **the real-number check comes first** and guards everything after it. Pass the **raw** student answer: no `radcan`, `trigsimp` or `float` before.

```
numerico: all_real_p(ans1);                                   /* node 1: false -> "write numbers" feedback */
nullo:    if numerico then zero_vector_p(args(ans1)[1]) else false;
par:      if numerico then parallel_p(args(ans1)[1], args(ans1)[2]) else false;
rk:       if numerico then exact_rank(ans1) else 0;           /* replaces rank() on student entries */
nosol:    if numerico then is(exact_rank(A) < exact_rank(addcol(A, b))) else false;
```
Single values: `real_number_p(ans1)`, then `exactly_zero_p(ans1)` or `equal_p(ans1, ta)`. An eigenvector test: `zero_vector_p` of the components of `A.x - lambda*x`. A zero vector is parallel to everything: test `zero_vector_p` first where the feedback must tell them apart.

**Limits** (all in the safe direction, never a false "zero"): a piece larger than 10^1000 or smaller than 10^-1000 is refused as "not a number"; an odd root of a non-literal negative base (`(2-sqrt(5))^(1/3)`) is refused (Maxima takes the complex value); only `+ - * / ^`, sqrt, exp, log, lg, root, trig and hyperbolic functions and their inverses, abs, `%pi`, `%e` count as numbers. `exact_rank` checks every minor: fine up to 4x5. Typical cost 0.1–0.3 s per cell.

**Changing the block:** edit `bank_tools/numcheck/numcheck.mac`, copy it here, and run `python bank_tools/numcheck/run_battery.py bank_tools/numcheck/numcheck.mac` on `cases.txt` and `adversarial.txt`; both must stay ALL PASS. A test keeps this copy identical to that file.

## The block

```maxima
/* @forbidwords: inf,minf,infinity,und,ind */
/* ==== numcheck: is a cell a genuine real number, and is it exactly 0? ====
   real_number_p(t)  true iff t is a finite real number written with numbers, pi, e and the usual functions
   exactly_zero_p(t) true iff t is a real number equal to 0 (exact on fractions; disguised zeros caught numerically)
   equal_p(a, b)     true iff the numbers a and b are equal
   all_real_p(M)     every cell of the matrix / list M passes real_number_p
   zero_vector_p(u)  every component of the list u is 0
   parallel_p(u, w)  u and w (lists) are proportional: every 2x2 minor is 0 (a zero vector is parallel to all)
   exact_rank(M)     rank of the numeric matrix M, deciding every minor with exactly_zero_p
   exact_rank / parallel_p / zero_vector_p assume the cells already passed all_real_p: check that first.
   How the zero test works: a fraction is compared with 0 exactly. Anything else is computed at p, 2p and
   4p digits, where p = 60 + the size of the biggest number in it (digits of the largest integer written,
   or of the largest or smallest value of any piece, e.g. exp(1000) counts as 434 digits).
   A non-zero number settles on the same value (to 20 digits) at two consecutive precisions; a zero gives
   only rounding noise that shrinks as the precision grows; anything else (noise that grows or jumps,
   e.g. 1/(a disguised zero)) is not a number. No absolute tolerance anywhere.
   Every internal name starts with nc_ : STACK refuses a student answer that uses a name the teacher's
   code assigns, so a local called a would make the answer "a" ungradable. */
nc_ops: ["+", "*", "^", "-", "/", sqrt, exp, log, sin, cos, tan, cot, sec, csc, asin, acos, atan, acot,
         sinh, cosh, tanh, asinh, acosh, atanh, abs];
/* rewrite STACK's lg(x), lg(x, b) and root(x, n) with log and powers (only if they occur) */
nc_norm(nc_e) := if atom(nc_e) or freeof(lg, nounify(lg), root, nounify(root), nc_e) then nc_e
  else block([nc_o: op(nc_e), nc_a: map(nc_norm, args(nc_e))],
    if nc_o = lg or nc_o = nounify(lg) then
      (if length(nc_a) = 1 then log(nc_a[1])/log(10) else log(nc_a[1])/log(nc_a[2]))
    else if nc_o = root or nc_o = nounify(root) then
      (if length(nc_a) = 1 then sqrt(nc_a[1]) else nc_a[1]^(1/nc_a[2]))
    else apply(nc_o, nc_a));
/* only numbers, %pi, %e and the operations above: rejects letters, inf, und, %i, true, strings,
   lists, sets, matrices, equations, unknown functions */
nc_tree_ok(nc_e) := if numberp(nc_e) then true
  else if atom(nc_e) then member(nc_e, [%pi, %e])
  else (member(op(nc_e), nc_ops) and every(nc_tree_ok, args(nc_e)));
/* value of nc_t with nc_p significant digits, as [real part, imaginary part]; false if not a number */
nc_val(nc_t, nc_p) := block([fpprec: nc_p, nc_b, nc_re, nc_im],
  nc_b: rectform(bfloat(nc_t)), nc_re: bfloat(realpart(nc_b)), nc_im: bfloat(imagpart(nc_b)),
  if bfloatp(nc_re) and bfloatp(nc_im) then [nc_re, nc_im] else false);
/* digits of the largest integer written in nc_e (numerators and denominators): big integers such as
   sin(10^400) or sqrt(10^800+1)-10^400 need that many extra digits, or they look like noise (= zero) */
nc_bigd(nc_e) := if ratnump(nc_e) then slength(string(max(abs(num(nc_e)), denom(nc_e))))
  else if atom(nc_e) then 0 else lmax(cons(0, map(nc_bigd, args(nc_e))));
/* size in digits of the biggest or smallest piece of nc_e (|log10| of its value, roughly):
   exp(1000) or exp(-500) inside an answer need that many extra digits for the same reason */
nc_magd(nc_e) := if atom(nc_e) then 0
  else lmax(cons(block([fpprec: 30, nc_w],
                   nc_w: errcatch(cabs(bfloat(nc_e))),
                   if nc_w # [] and bfloatp(nc_w[1]) and is(nc_w[1] > 0)
                     then ceiling(abs(log(nc_w[1]))/log(bfloat(10))) else 0),
                 map(nc_magd, args(nc_e))));
nc_vals(nc_t) := block([nc_v1, nc_v2, nc_v3, nc_p],
  nc_p: 60 + nc_bigd(nc_t),
  if nc_p > 1060 then return(false),   /* an integer with over 1000 digits inside a non-fraction: refused, too slow to decide */
  nc_p: max(nc_p, 60 + nc_magd(nc_t)),
  if nc_p > 1060 then return(false),   /* a piece bigger than 10^1000 or smaller than 10^-1000: refused, same reason */
  nc_v1: nc_val(nc_t, nc_p), nc_v2: nc_val(nc_t, 2*nc_p), nc_v3: nc_val(nc_t, 4*nc_p),
  if nc_v1 = false or nc_v2 = false or nc_v3 = false then false else [nc_v1, nc_v2, nc_v3]);
/* the same quantity at p and 2p digits: non-zero, and the two agree to 20 digits (relative) */
nc_stable(nc_x, nc_y) := block([fpprec: 60],
  is(abs(nc_y) > 0) and is(abs(nc_x - nc_y) <= abs(nc_y) / 10^20));
/* nc_y is at least nc_f orders of magnitude smaller than a non-zero nc_x */
nc_shrink(nc_x, nc_y, nc_f) := block([fpprec: 60], is(abs(nc_x) > 0) and is(abs(nc_y) <= abs(nc_x) / 10^nc_f));
nc_is0(nc_x) := not is(abs(nc_x) > 0);
/* one component (1 = real part, 2 = imaginary part) at the three precisions:
   "nonzero" = settles on a stable value; "zero" = only rounding noise, shrinking as the precision grows
   (a disguised zero); "undef" = neither: noise that grows or jumps, e.g. 1/(a disguised zero) */
nc_kind(nc_vs, nc_k) := block([nc_x: nc_vs[1][nc_k], nc_y: nc_vs[2][nc_k], nc_z: nc_vs[3][nc_k]],
  if nc_stable(nc_x, nc_y) or nc_stable(nc_y, nc_z) then "nonzero"
  else if nc_is0(nc_z) or (nc_is0(nc_x) and nc_is0(nc_y))
          or (nc_is0(nc_y) and nc_shrink(nc_x, nc_z, 15))
          or (nc_shrink(nc_y, nc_z, 10) and (nc_is0(nc_x) or nc_shrink(nc_x, nc_y, 5))) then "zero"
  else "undef");
/* the quantities that must NOT be 0 for nc_e to be defined: denominators, bases of negative or
   non-numeric powers, log arguments, cos under tan/sec, sin under cot/csc. Checked one by one, because
   1/(a disguised zero) can come out of the numerics as 0.0 instead of an error */
nc_sing(nc_e) := if atom(nc_e) then [] else block([nc_o: op(nc_e), nc_a: args(nc_e), nc_own: []],
  if nc_o = "/" then nc_own: [nc_a[2]]
  else if nc_o = "^" and not (numberp(nc_a[2]) and is(nc_a[2] > 0)) then nc_own: [nc_a[1]]
  else if nc_o = log then nc_own: [nc_a[1]]
  else if nc_o = tan or nc_o = sec then nc_own: [cos(nc_a[1])]
  else if nc_o = cot or nc_o = csc then nc_own: [sin(nc_a[1])],
  append(nc_own, apply(append, map(nc_sing, nc_a))));
/* a number that is not 0 (it may be complex: log(-2) is fine as a log argument check) */
nc_nonzero(nc_s) := block([nc_c: nc_check(nc_s)], nc_c[1] and not (nc_c[2] and nc_c[3]));
/* [is it a number?, is its imaginary part 0?, is its real part 0?] -- the one place where the work is done */
nc_check(nc_t) := block([nc_vs, nc_re, nc_im],
  nc_t: nc_norm(nc_t),
  if not nc_tree_ok(nc_t) then return([false, false, false]),
  if ratnump(nc_t) then return([true, true, is(nc_t = 0)]),
  if not every(nc_nonzero, nc_sing(nc_t)) then return([false, false, false]),
  nc_vs: nc_vals(nc_t),
  if nc_vs = false then return([false, false, false]),
  nc_re: nc_kind(nc_vs, 1), nc_im: nc_kind(nc_vs, 2),
  if nc_re = "undef" or nc_im = "undef" then [false, false, false]
  else [true, is(nc_im = "zero"), is(nc_re = "zero")]);
/* errcatch: any error inside (log(0), overflow, ...) means "not a number", never a crash */
nc_safe(nc_t) := block([nc_r], nc_r: errcatch(nc_check(nc_t)),
  if nc_r = [] then [false, false, false] else nc_r[1]);
real_number_p(nc_t) := block([nc_c], nc_c: nc_safe(nc_t), nc_c[1] and nc_c[2]);
exactly_zero_p(nc_t) := block([nc_c], nc_c: nc_safe(nc_t), nc_c[1] and nc_c[2] and nc_c[3]);
equal_p(nc_x, nc_y) := exactly_zero_p(nc_x - nc_y);
/* ---- for vectors and matrices ---- */
nc_cells(nc_m) := if matrixp(nc_m) then apply(append, args(nc_m)) else if listp(nc_m) then nc_m else [nc_m];
all_real_p(nc_m) := every(real_number_p, nc_cells(nc_m));
zero_vector_p(nc_u) := every(exactly_zero_p, nc_cells(nc_u));
parallel_p(nc_u, nc_w) := block([nc_ok: true],
  for nc_i: 1 thru length(nc_u) - 1 do for nc_j: nc_i + 1 thru length(nc_u) do
    if nc_ok and not exactly_zero_p(nc_u[nc_i]*nc_w[nc_j] - nc_u[nc_j]*nc_w[nc_i]) then nc_ok: false,
  nc_ok);
/* subsets of {1..n} with nc_k elements, each as a sorted list */
nc_subsets(nc_n, nc_k) := map(listify, listify(powerset(setify(makelist(nc_i, nc_i, 1, nc_n)), nc_k)));
exact_rank(nc_m) := block([nc_found: false, nc_res: 0],
  for nc_k: min(length(nc_m), length(nc_m[1])) step -1 thru 1 do if not nc_found then (
    for nc_rows in nc_subsets(length(nc_m), nc_k) do
      for nc_cols in nc_subsets(length(nc_m[1]), nc_k) do
        if not nc_found and not exactly_zero_p(determinant(
             genmatrix(lambda([nc_a, nc_b], nc_m[nc_rows[nc_a], nc_cols[nc_b]]), nc_k, nc_k)))
          then (nc_found: true, nc_res: nc_k)),
  nc_res);
```
