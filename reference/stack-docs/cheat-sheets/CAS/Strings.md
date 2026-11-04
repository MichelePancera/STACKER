---
title: Maxima strings in STACK
summary: string()/stringp, the no-way-back-to-an-expression rule, and the LaTeX-backslash-protection tool.
covers: [maxima:string, maxima:stringp]
source: on-demand/CAS/Strings.md
---

# Maxima strings — cheat sheet

`stringp(ex)` tests for a string; `string(ex)` renders any expression as a string.

## Key facts
- **There is NO way to parse a string back into a Maxima expression** (`parse_string` is not supported). So a string input's value stays a string forever — only use string inputs when the *answer* is genuinely a string.
- **Experienced authors almost never use string-match tests** — the point of STACK is to establish *mathematical* properties. For language answers prefer the [Damerau-Levenshtein distance](../Topics/Levenshtein_distance.md) over an exact match. The four string answer tests (String, StringSloppy, Levenshtein, SRegExp) are in [Answer_Tests/String](../Authoring/Answer_Tests/String.md).

## LaTeX in strings
Backslashes must be doubled in Maxima strings (`"\\( f(n)=\\sin(n\\pi) \\)"`) — tedious and error-prone. STACK has a one-off tool: adminui chat page → "Send general feedback to the CAS" → **"Protect slashes within Maxima string variables"** (adds slashes each time it's run, so use once). Write and proof-read the LaTeX normally first, then convert.
