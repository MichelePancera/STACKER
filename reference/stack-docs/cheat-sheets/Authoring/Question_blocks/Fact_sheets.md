---
title: Fact sheets ([[facts:tag]])
summary: STACK's built-in formula sheets — insert a standard reference table/identity set into any CASText by tag.
covers: [block:facts]
source: on-demand/Authoring/Question_blocks/Fact_sheets.md
---

# Fact sheets — cheat sheet

Insert a ready-made "formula sheet" fragment into any [CASText](../../Authoring/CASText.md):
```
[[facts:tag]]
```
These are basic HTML strings stored in the language files (so they localise). Use them for a *consistent* presentation of standard reference material rather than re-typing it per question.

## Available tags
| Tag | Contents |
|---|---|
| `greek_alphabet` | Greek letters (upper/lower/name table) |
| `alg_inequalities` | meaning of `>`, `<`, `≥`, `≤` |
| `alg_indices` | laws of indices |
| `alg_logarithms` | laws of logarithms + change of base |
| `alg_quadratic_formula` | the quadratic formula |
| `alg_partial_fractions` | partial-fraction decomposition rules |
| `trig_degrees_radians` | degree↔radian conversion |
| `trig_standard_values` | sin/cos/tan at 30/45/60° |
| `trig_standard_identities` | standard trig identities |
| `hyp_functions`, `hyp_identities`, `hyp_inverse_functions` | hyperbolic functions/identities/inverses |
| `calc_diff_standard_derivatives` | standard derivatives table |
| `calc_diff_linearity_rule`, `calc_product_rule`, `calc_quotient_rule`, `calc_chain_rule`, `calc_rules` | differentiation rules (`calc_rules` = product+quotient+chain together) |
| `calc_int_standard_integrals` | standard integrals table |
| `calc_int_linearity_rule`, `calc_int_methods_substitution`, `calc_int_methods_parts`, `calc_int_methods_parts_indefinite` | integration rules/methods |
| `free_text` | student guidance for free-text inputs (markdown/AsciiMath/LaTeX) |

(The exact set is version-dependent — check the live language files if a tag is missing.)
