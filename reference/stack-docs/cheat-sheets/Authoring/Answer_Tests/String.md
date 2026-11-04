---
title: String-matching answer tests (String, StringSloppy, SRegExp, Levenshtein)
summary: Exact, sloppy, regular-expression and typo-tolerant string matching, with their case, whitespace and escaping traps.
covers: [answertest:String, answertest:StringSloppy, answertest:SRegExp, answertest:Levenshtein]
source: on-demand/Authoring/Answer_Tests/String.md
---

# String-matching answer tests — cheat sheet

- **String** — exact string equality. `TESTOPTIONS:` none. Traps: case and inner whitespace count (`" Hello "` ≠ `"Hello"`); to trim the ends write `SANS: strim(" ", ans1)`. A non-string SANS is compared as its string form: `sin(x^2)` matches `"sin(x^2)"`, `pi^2/6` does not match `"%pi^2/6"`.
- **StringSloppy** — equality after deleting every space, tab and newline **and lower-casing both** (`" hel   lo "` matches `"hello"`). `TESTOPTIONS:` none. Trap: case-insensitive, unlike String; every other character still counts (`"hel lo"` ≠ `"Hel*lo"`).
- **SRegExp** — true if the pattern matches anywhere in the student's string (Maxima `regex_match`, pregexp syntax). `TESTOPTIONS:` none. SANS: the string; TANS: the pattern (not the input's model answer). Traps:
  - both must be Maxima strings, else the test errors (`ATSRegExp_SA_not_string`): from an algebraic input put `sa:string(ans1)` in the feedback variables and use `SANS: sa`.
  - unanchored: `"aab"` matches `"(aaa)*b"`; for the whole string write `"^…$"` (then a leading space fails).
  - double every backslash (`"\\s+"`); `string_to_regex("sin(x)")` escapes a literal; `(?i:…)` makes a group case-insensitive.

  For a flag: `regex_match_exactp(pattern, str)` is true iff the first match is the whole string.
- **Levenshtein** — typo-tolerant match against allowed strings, with a deny list. `TESTOPTIONS:` the similarity threshold, e.g. `0.9`, or a list `[0.9, CASE]`, `[0.9, WHITESPACE]`, `[0.9, CASE, WHITESPACE]`. TANS: `[[allowed strings], [denied strings]]`; allowed non-empty, denied may be `[]`. Similarity = 1 − levenshtein(s,t)/(longer length). True iff the closest allowed string reaches the threshold and no denied string is strictly closer (a tie goes to allowed). By default both sides are upper-cased and whitespace is trimmed and collapsed to single spaces; `CASE` makes case count, `WHITESPACE` keeps whitespace as typed. Traps: SANS must be a string (string input); an expression gives `ATLevenshtein_SA_not_string`. Feedback: a pass that isn't exact shows the student the closest allowed string; otherwise none. Use it for: short typed words where a spelling slip should pass, with the near-miss wrong words in the deny list.
