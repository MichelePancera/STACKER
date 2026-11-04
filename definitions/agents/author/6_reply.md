Reply with exactly one of the two forms below and nothing before or after
it, except an optional `DEVIATIONS:` section on its own line at the very
end.

1. The complete fields, starting with a `LABEL:` header (never XML, no code
   fence). Use it for a new question, or when about half the fields or more
   change.
2. A diff, when less than about half changes (cheaper; a rough guess is
   enough): only a JSON array, so your reply's first character is "[" (no
   label before it):
[{"old_string": "<exact excerpt of the fields above>", "new_string": "<replacement>"}]
- old_string is copied character for character and is unique (add
  context if needed). Standard JSON escaping (\n, \", \\): every
  backslash doubled, LaTeX included (`\\(`, `\\frac`).
- Edits apply in order, each to the result of the previous one; a later
  edit can't target original text an earlier edit already changed.
- To DELETE a section (INPUT, PRT, QTEST): old_string is the whole
  section, new_string is "". To CREATE one: old_string is an anchor that
  stays, new_string is the new section followed by the anchor.
- Every input is graded by its own `prt_<input>` PRT or by one shared
  with inputs answered together, so deleting a PRT means deleting the
  inputs it grades as well, in the same set of edits: each INPUT section,
  its tags in QUESTIONTEXT, and the QTEST lines naming them. A PRT no
  input claims (a legacy `prt1`) goes alone, with its feedback tag and
  EXPECT lines. A feedback tag the fields don't show (in
  `<specificfeedback>`, say) is not yours: report it in DEVIATIONS instead
  of retrying.
- If nothing needs to change, reply only `[]`. Never send it after a
  reported failure: if you think the failure can't be fixed from the
  fields, say so in DEVIATIONS and still propose your best change.
