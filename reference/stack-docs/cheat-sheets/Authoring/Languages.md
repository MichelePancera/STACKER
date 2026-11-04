---
title: Multilingual content (languages)
summary: STACK's [[lang]] blocks (recommended) vs the Moodle multilang filter, and the input-tags-must-be-outside-lang-blocks rule.
covers: [block:lang, maxima:is_lang]
source: on-demand/Authoring/Languages.md
---

# Multilingual content — cheat sheet

Two systems: STACK's own **`[[lang]]` blocks (recommended)** and the Moodle multilang filter. Avoid the TinyMCE editor for multilingual STACK content — it "cleans up" (ruins) multilang spans and JavaScript.

## STACK `[[lang]]` blocks
```
[[lang code='fi']]...suomeksi...[[/lang]]
[[lang code="en,other"]]...English (also the fallback)...[[/lang]]
```
- Special code **`other`** is the fallback when nothing matches; comma-separated codes allowed; order follows first appearance in the question text.
- **Only ONE code matches in the whole question** — you can't nest `en` then refine with `en_gb`/`en_us`. If the VLE uses `en_us` and it appears anywhere, that's the only match.
- Works in inline CASText (`castext("[[lang code='en']]...[[/lang]]")`) and inside inline SVG (`<title>`/`<text>`) for translating pictures. Needs language packs installed, but no extra filter.

## Language in the CAS
- **`%_STACK_LANG`** — string of the user's language (default `"en"`).
- **`is_lang(code)`** — predicate, true if the current language is `code`.
- **`stackfltsep`** — the decimal separator in force (`"."` or `","`).

## Moodle multilang filter (alternative)
`<span lang="en" class="multilang">...</span>` blocks; first block is the default if none match. Must run *before* the MathJax filter.
- **Input/validation tags must sit OUTSIDE the multilang blocks** — the question text may not contain two input/validation fields of the same name, so put `[[input:ans1]]`/`[[validation:ans1]]` once, outside the per-language spans.
- **PRT-node feedback trap**: STACK concatenates multilang feedback from several nodes, so blocks of the same language end up adjacent and the filter shows only the last. Separate them (wrap each in `<p>`, or a `<br>`/`&nbsp;`) to force new blocks.
