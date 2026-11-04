# STACK cheat-sheets

Minimal, practical distillations of the STACK reference — one cheat-sheet per
`on-demand/` doc. **This is the retrieval atom.** The deterministic
construct→page table (`agents/reference_rules.py`) points at these sheets;
a matrix input in a question pulls `Authoring/Inputs/Matrix_input.md`, whole,
in front of the agent.

Written for a Sonnet-class model that already knows HTML, Maxima, undergraduate
maths, and math pedagogy. So a sheet keeps only what is genuinely STACK-specific:
the composition grammar, and the **gotchas** (especially silent failures) STACK
diverges on. It drops the explanatory prose a capable model doesn't need.
Rationale and the whole design: see `PROJECT_LOG.md` (2026-07-30).

## Rules

- **The sheet is the chunk.** One construct → one small, self-contained sheet,
  injected whole. Do not split a sheet further — half a rule set is worse than
  none.
- **Lead with the silent-failure gotchas**, in bold. Those are the facts nothing
  else in the pipeline catches (no API error, no test) — the reason the sheet
  exists at all.
- **Keep provenance.** Every sheet's `source:` names the on-demand file it came
  from, so it can be re-checked against the original (and against live STACK).
- **Flag uncertainty, don't enshrine it.** If content looks version-dependent,
  set the `stale:` field rather than presenting it as settled fact.

## Frontmatter schema

```yaml
title:   Human title.
summary: One line — what this sheet is for. Feeds the manifest and any future
         semantic index.
covers:  The constructs this sheet answers to, in the SAME vocabulary as the
         table's triggers. This is the join key between table and sheet.
source:  on-demand/<path> the sheet was distilled from.
stale:   (optional) what about this sheet is version-dependent / unverified.
```

### `covers` tag vocabulary (aligned to `agents/reference_rules.py`)

| Prefix | Means | Example |
|---|---|---|
| `input-type:` | value inside an `<input>`'s `<type>` | `input-type:numerical` |
| `answertest:` | a PRT node's `<answertest>` | `answertest:AlgEquiv` |
| `block:` | a `[[…]]` question block | `block:parsons` |
| `maxima:` | a Maxima function/idiom in QV/feedback vars | `maxima:rand_with_prohib` |
| `option:` | an input option | `option:mindp` |

`MANIFEST.md` aggregates every sheet's `summary` + `covers` in one place — the
human map, and what the table is validated against (a rule pointing at a sheet
that doesn't exist, or a `covers` tag no rule targets, is a drift bug).

## Status

In progress — migrating the 128 `on-demand/` files. The originals are left in
place during the transition (whether the sheets eventually *replace* the prose
pages or sit in *front* of them as a fetchable fallback is still open).
