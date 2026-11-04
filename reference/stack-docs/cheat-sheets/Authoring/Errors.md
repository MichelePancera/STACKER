---
title: Authoring validation errors
summary: Why saving a question fails — forbidden/redefined functions, "unclear substitution" errors, and the ev-in-4.4 ordering quirks.
covers: [maxima:subst, maxima:ev]
source: on-demand/Authoring/Errors.md
---

# Authoring validation errors — cheat sheet

Errors thrown when validating/saving a question (STACK's security system inspects your code). Top advice: don't redefine Maxima names, don't reuse one name for a function and a variable, prefer `subst`/`at` over `ev` for substitutions, never write to an input variable.

## Common causes
- **Redefining internal functions/constants** (e.g. `append`) is forbidden — the system relies on them. Rename yours.
- **Forbidden functions/variables** — some are blocked (system access, excessive load, awkward return values). Just use other names.
- **"Unclear substitutions"** — if a `subst` target is built by complex code the validator can't see what's being redefined, so it flags *everything* as "potentially redefined". Fixes: (a) hard-code the substitution names where possible (e.g. an ODE's constants are always `%k1`, `%k2` — `subst([%k1=A,%k2=B], solution)`), or (b) use `ev(df, sub)` instead of `subst(sub, df)` for the awkward case, or (c) use `SubstEquiv` to accept any constant names. (Much rarer since the 4.4 security change.)
- **Using the student's answer as a function name** is forbidden — rewrite as a switch: `if is(ans1=sqrt) then val:sqrt(4) elseif is(ans1=sin) then ...` (also applies to MCQ inputs). And you may not *write to* the input variable (since 4.3) — store elsewhere.

## `ev` quirks in 4.4 (security model reorders execution)
- **`expand` + substitution in one `ev` may expand before substituting** — split them: `tmp:ev(x^3,x=x+1); tmp:ev(expand(tmp));`.
- Substitutions may happen too late when the target needs security validation → **do substitutions with `subst`/`at`, and evaluation flags separately with `ev`**.
- `noeval` may not work (rarely needed in STACK; use nounification instead). Adding `eval` as an extra `ev` flag helps only if no substitution's LHS appears in its RHS.

## Performance recommendations
- Don't reuse one `tmp` variable for everything — many small dependency graphs validate faster than one big one, and a big graph can block identifiers from being used as function names.
- Keep a name one type throughout (a matrix `A` shouldn't later become a list/function).
- Call `local()` as the *first* statement in a `block`/`lambda` so scope graphs separate cleanly.
