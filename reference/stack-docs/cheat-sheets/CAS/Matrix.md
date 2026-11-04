---
title: Matrices & vectors in STACK
summary: Matrix operators and row-ops, showing working un-evaluated (zip_with_matrix), and controlling bracket display (lmxchar, stack_matrix_col).
covers: [maxima:rref, maxima:zip_with_matrix, maxima:lmxchar, maxima:stack_matrix_col, maxima:matrix]
source: on-demand/CAS/Matrix.md
---

# Matrices & vectors — cheat sheet

(See also the [linear algebra topic](../Topics/Linear_algebra/index.md).)

## Operators & operations
- **`.` = non-commutative / matrix product; `*` = element-wise.** (A common student/author confusion.)
- Row ops: `rowswap(m,i,j)`, `rowadd(m,i,j,k)` (`m[i] += k*m[j]`), `rowmul(m,i,k)`; `addrow`/`addcol` append. Reduced row echelon: **`rref(m)`** (STACK-provided).
- Element assign: `m[1,2]:3` or `setelmx(x,i,j,M)`.

## Showing working (un-evaluated steps)
With `simp:false`, use STACK's **`zip_with_matrix(A,B)`** to build the intermediate `[1+1 | 2-1; ...]` matrix, then `ev(C,simp)` for the result:
```
A:matrix([1,2],[4,5]); B:matrix([1,-1],[1,2]);
C:zip_with_matrix(A,B);  D:ev(C,simp);
```
then CASText `\[ {@A@}+{@B@}={@C@}={@D@} \]`. For multiplication you must loop with `zip_with` and simplify indices before indexing (a `simp:false` wrinkle).

## Bracket & column display
- **`lmxchar`** sets the matrix's left bracket: site default, or per-question `lmxchar:"(";`, or per-matrix `{@(lmxchar:"|", m)@}`. It's global — reset it before the next matrix.
- **STACK only displays matrices with MATCHING brackets.** For a piecewise `\left\{ ... \right.` (one-sided), display the matrix bracket-less with `lmxchar:""` and add the `\left\{ ... \right.` yourself in CASText.
- Column alignment: `stack_matrix_col(m)` returns the `c`/`l`/`r` string (default all `c`); redefine before `%_stack_preamble_end;` to affect input validation too.
