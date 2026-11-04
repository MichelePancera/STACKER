# Authoring rules

House rules for every STACK question in a bank this project works on,
whoever writes it: the pipeline, a Claude session, or a person. Approved by
Michele 2026-10-02 (cleanup review C8). "Agents" says where the pipeline
enforces each rule.

## 1. Every question

**1.1 Penalty: a setting, not a rule** (Michele, 2026-10-09). A new
question defaults to `<penalty>0</penalty>` (his preference); the Author or
a person sets any other value with the `PENALTY:` field, and an edit keeps
the question's own unless asked. Agents: qtest expectations follow the
question's penalty automatically.

**1.2 Follow-through scores 1.** A later part that is wrong against the
true answer but right relative to the student's own earlier wrong answer
gets full marks, and its feedback says the error was counted earlier.
Partial credit for a partly right answer stays partial.
Agents: Author (grading), Planner (plan and review).

**1.3 A randomised conclusion varies.** A yes/no or classification answer
takes every value, about equally often. Draw the case first
(`caso: rand(n)`), build the data from it, show it in the question note.
Agents: Author, Planner (plan and review).

**1.4 Test unusual correct answers.** Per PRT, grade correct answers
written unusually (rearranged, factored, scaled, another point, `y = ...`)
on several seeds and keep them as qtests. Grade by property where possible
(up to a scalar, membership), not by exact match. A correct answer marked
wrong is the costliest failure. By hand:
`python bank_tools/stackcheck.py grade FILE.xml SEED ans1=...`
Agents: the Author adds one or two such qtests by default; the Planner
names any that matter.

**1.5 Use only what the course has taught** by that point.
Agents: Planner (asks the teacher when unsure).

**1.6 Numbers typed by the student go through the shared check**
(`bank_tools/numcheck/`), and their inputs forbid
`inf,minf,infinity,und,ind`. Never `constantp`, `radcan` alone or a fixed
float tolerance. Agents: Author (cheat-sheet `Genuine_numbers_and_zero`).

**1.7 The worked solution stands alone:** no reference to a source
statement the student never saw. Agents: Author.

## 2. Moodle's importer

The local STACK-API checks neither of these.

**2.1 Import-safe XML only.** Never a compact question: Moodle fills
missing elements with its own, version-dependent defaults (STACK 4.11.1
turns a missing `<falsescore>` into 1). Guards: the pipeline expands every
write (`agents/question_bank.py`), `bank_tools/stackcheck.py test` warns,
the bank's pre-commit hook refuses (`agents/bank_hooks.py`). Fix a file:
`python bank_tools/expand_for_moodle.py FILE.xml`

**2.2 Every input has `[[validation:name]]`** in the question text,
dropdowns and `notes` too, or the import fails. Agents: Author.

## 3. Where the question is used

**3.1 In a PreTeXt book,** PRT feedback goes in `<specificfeedback>`, or
PreTeXt drops it silently. The opposite of the Moodle convention the
Author follows (feedback tags next to their inputs).

## 4. Trieste linear algebra only

- No notion before its unit introduces it (no rank in Unit 4).
- Unit 7: "vettore della giacitura", not "vettore direzione"; `A^3(R)`, not
  `A_3(R)`; no mixed or vector product.

No agent reads these; they reach the Planner through the teacher or the
issue.
