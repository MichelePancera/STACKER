---
title: Atoms, subscripts & LaTeX display (texput)
summary: Why a1 ≠ a_1, how STACK splits underscored atoms for subscript display, texput, tex_plain_atoms, and texsub.
covers: [maxima:texput, maxima:texsub, option:consolidatesubscripts, maxima:tex_plain_atoms]
source: on-demand/CAS/Subscripts.md
---

# Atoms, subscripts & display — cheat sheet

Everything in Maxima is an *atom* (integer/float/string/name) or an *expression* (operator + args). `texput` overrides an atom's LaTeX: `texput(blob, "\\diamond")`. Placed in question variables it affects display *everywhere including inputs* (so validation echoes it too).

## Silent-failure gotchas
- **The underscore is NOT an operator**, so `a_1` is a single atom. **`a1`, `a_1` are different atoms and NOT algebraically equivalent** — to forgive students mixing them, use the input option `consolidatesubscripts` (see [Input_options](../Authoring/Inputs/Input_options.md)). `(a_b)_c` is invalid syntax; `a_b_c` is one valid atom.
- **STACK splits an underscored atom `A_B` for display**: it `tex()`s `A` and `B` separately and joins with a subscript, giving \(A_B\) (core Maxima would give literal `{\it A\_B}`). Consequence: **the parts validate separately** — if `h` is a (forbidden) question variable and a student types `x_h`, the `h` makes their input invalid. Choose variable names to avoid this.
- `A1`, `A_1`, `A[1]`, `A01` all render identically as \(A_1\). To show `A1` *without* a subscript, set `tex_plain_atoms:true` (before `%_stack_preamble_end` so inputs see it).

## texput with subscripts
`texput(A,"{\\mathcal A}"); texput(B,"\\diamond");` → `A_B` shows as \(\mathcal{A}_\diamond\). To give one specific underscored atom its own display AND keep splitting elsewhere, texput the whole atom — STACK checks the texput property list first and won't split it:
```
texput(F, "{\\mathcal F}");
texput(F_1, "{F_1}");   /* F_1 stays F_1, but F_alpha still splits to F_α */
```
Units code assumes single letters are units (`F`→Farad, Roman type) — texput specific atoms to escape that.

## When you need `A_{1,2}` (comma subscript)
`A_sequence(1,2)` won't work (it's a function call, not an underscored atom). Use the inert display function **`texsub(a,b)`** → \(a_b\): `texsub(A, sequence(1,2))` → \(A_{1,2}\). (Note `texsub(theta,07)` drops the leading zero — pass `"07"` as a string, or texput the whole atom.)

`texput` is global to a question — no per-location display of the same atom.
