# Sorting the rules: first draft (Claude, 2026-10-14, for Michele to change)

Every rule in `definitions/agents/*.md` and `AUTHORING_RULES.md`, with a
proposed label. Where a rule sits: A = Author, P = Planner, C = Concierge,
R = Retriever, AR = AUTHORING_RULES.md, followed by the section.
**?** = I'm unsure of the label; your call.

Change a label by moving the line. Write a comment anywhere.

**Michele, 2026-10-14:**
- Questions 1 and 2 (what the labels decide, one or two kinds of style): **decided tomorrow**, together with splitting the agents' prompts into pieces.
- Question 3: **one shared file** for the rules the Planner and the Author share. It's built with the split, not before.
- Question 4: Claude decides for now. The ?s are resolved below, each marked **(decided)**.

## What the labels would mean (proposal)

| Label | What it is | Who can change it |
|---|---|---|
| **Requirement** | What any STACK question must have, whoever writes it (the #12 spec) | Nobody, through the layers |
| **Role** | The agent's job, its place in the pipeline, output format, tools, permissions | The system (Everyone: issue/PR) |
| **STACK technique** | How to build something in STACK without a silent failure | The system (Everyone: issue/PR) |
| **Pedagogy** | Our choices about what makes a good question | A default: a bank's or a person's rules may override it |
| **Style: question** | How the question's text and solution read | A default: may be overridden |
| **Style: talk** | How the agent talks to the person | A default: may be overridden |

Today the code says: a layer's rule wins over the agent's instructions,
except the output format and the tools. With the labels, that becomes
exact: the last three rows may be overridden, the first three may not.

---

## Requirement

- Every input, dropdowns and notes included, has its `[[validation:]]` tag, or Moodle rejects it. (A Question text; AR 2.2)
- Import-safe XML only, never compact. (AR 2.1; enforced in code)
- PRT feedback is where the student sees it: its `[[feedback:]]` tag in the question text, never hidden. (A Question text)
- A randomised question has a question note showing the values that tell variants apart. (A Output, Question text)
- Draws that break the question are excluded (k = -1 in ∫x^k, a vanishing leading coefficient). (A Randomisation)
- The question has tests, at least the correct answer at full marks. (A Qtests) **(decided)** The STACK developer named tests as a requirement. How many beyond that is pedagogy (below).
- Every expected test outcome holds for every draw. (A Qtests)
- Missing from our files, named by the STACK developer: a version number, a name. (The code sets the name today.)

## Pedagogy

- Follow-through is the default whenever a later answer can depend on an earlier one; it scores 1, and its feedback says the error was counted earlier. Partial credit stays partial. (AR 1.2; P What STACK can do; A Grading)
- A yes/no or classification conclusion takes every value about equally often. (AR 1.3; P Randomisation; A Randomisation, technique part: draw `caso` first)
- Use only notions the course has taught by this point; ask when unsure. (AR 1.5; P A good question)
- Serves its objective; understanding over procedure; the tool that helps the topic; randomisation that varies something that matters; feedback that answers the actual mistake. (P A good question)
- Validity: the chosen input type still tests what the question claims (multiple choice on "solve" tests checking). (P A good question)
- Name what it asks (recall … criticise a fallacy); construct-an-example and criticise-a-fallacy are underused. (P A good question)
- Trade-offs worth naming: seen/unseen, guided/independent, product/process, structure/freedom. (P A good question)
- Name each dimension of variation and its range; the worked solution stays the same. (P Randomisation)
- Randomise what you need to control (the roots), not surface coefficients. (P Randomisation)
- Disguise a constructed answer with a transform (A = P D P⁻¹). (P Randomisation) **(decided)** pedagogy: it's how to design the variation. The STACK detail (a real Jordan block) stays under technique.
- A well-known mistake gets its own feedback branch; invent none. (P Randomisation; A Grading)
- Test unusual correct answers (rearranged, factored, scaled…): one or two qtests by default; a correct answer marked wrong is the costliest failure. (AR 1.4; A Qtests) **(decided)** pedagogy: our quality bar, beyond the minimum spec.
- Grade by property where you can (up to a scalar, membership), not by match with one model answer. (AR 1.4; A Grading) **(decided)** pedagogy, for the same reason.
- When the student must compute by hand, forbid the CAS function that would do it. (A Inputs)
- ~~Penalty 0 for a new question.~~ (AR 1.1) **(decided)** in neither file: it's a setting (Settings > Question defaults), applied by the code. Only the Author's line on `PENALTY:` stays, under Role.

## Style: question

- Never "simplify": name the operation. (A Question text)
- State the required precision or exact form. (A Question text)
- The worked solution speaks to the student, stands alone (no reference to a source the student didn't see), and shows each step's working. (AR 1.7; A Question text)

## Style: talk

- C: Be brief; as little friction as possible.
- C: Read readiness as you would from a person ("not yet, tell me about X first" means keep going).
- P: Short messages, one question at a time, the most important first.
- P: Never use the user's name.
- P: On approval, one line of chat at most.

## STACK technique

- Author, Question text: define each displayed expression once and show it as `{@p@}`, never assemble signs by hand · text differing by case with `[[if]]`, never Maxima strings holding HTML · `/* */` only in Maxima fields · `{#…#}` for jsxgraph/parsons, `{@…@}` to display · the solution shows working, `{@a*b@}` displays only the product.
- Author, Maxima: no `c ? a : b` · no variable `v` that reads as a function in `v(...)` · `stack_include("contribl://…")`.
- Author, Inputs: `SHOWVALIDATION: 0` where nothing can surprise, on where it can · `FORBIDFLOAT: 0` for a decimal answer · a question-variable name the student must type goes in `ALLOWWORDS`.
- Author, Grading: TEST always AlgEquiv against a flag from FEEDBACKVARIABLES · copy recipes from Grading_recipes · no specialised answer test · numbers typed by the student through the shared check, with `inf,minf,…` forbidden; never `constantp`, `radcan` alone, a float tolerance (also AR 1.6) · only the branch that ends the tree scores.
- Author, Qtests: arithmetic recipes wrapped in `ev(…, simp)` · never a value the input rejects, but check the restriction is really there · a wrong value wrong for every draw.
- Planner: What STACK can do (the list of answers and checks) · follow-through isn't always possible (the two-lines example) · ANSWER TESTS say what to check, never which test · never suggest a qtest for a value the input rejects · diagonalisable needs distinct entries, "no" needs a real Jordan block.
- Retriever: AlgEquiv against a flag, so rounding/tolerance needs the grading-recipes sheet.
- AR 3.1: in a PreTeXt book, PRT feedback goes in `<specificfeedback>` (the opposite of the Moodle rule above). **(decided)** not in the shared instructions: it belongs to the PreTeXt banks' `bank_rules.md`. Better still, it becomes a bank setting ("where the questions are used: Moodle / PreTeXt"), like the target STACK version (#9), so that the code picks the right rule. Otherwise a bank rule would have to override a technique rule.

## Role

- C: everything else in the Concierge file: never designs content; what a bank, a branch and an issue are; filing an issue with its branches in one move; nothing created unless asked; handoff only through the tools; repo admin power only on an explicit current instruction; previews and exports show main; ending.
- P: a topic that grades badly by machine: say so, don't force a poor question. **(decided)** role: it's the Planner's job to say what STACK can't do well.
- P: the job (a good question, a plan the Author can run without deciding); expertise pedagogical, STACK general; where it sits in the pipeline; GOAL and STRUCTURE explored, not assumed; confirm the follow-through principle, work out the specifics; multilingual never planned here; the plan format and its sections; approval and ending; settings; reference.
- A: the output fields and their format; deviations from the plan; edits keep what was right; never narrow randomisation to pass a qtest; the default qtest set (correct, unusual correct, trivially wrong; never one per end node); reference and `read_issue`.
- R: the whole file.
- C + P: Remembering and Reporting (the same lines in both).

## Not for the shared instructions

- AR 4, Trieste linear algebra only (no rank in Unit 4; Unit 7 wording; no vector product): **move to that bank's `bank_rules.md`**, now that the layer exists. No agent reads it today.

---

## Questions for Michele

1. **What the labels are for.** My proposal is the table above: the label decides whether a bank's or a person's rules can override the rule. Is that what you meant by sorting, or is it mainly for #12 and for reading?
2. **Two styles or one?** How a question reads and how an agent talks are different things a person would change separately.
3. **Where the rules live afterwards.** Follow-through, varying conclusions and only-taught-notions are written three times today (AR, Planner, Author). One option: a shared `definitions/question_rules.md` (requirements, pedagogy, question style) that the Planner and the Author both receive, and `AUTHORING_RULES.md` becomes that file. The agent files keep role, technique and talk. The other option: headings by label inside each agent's file, a smaller change.
4. **The ?s** above.

---

## The plan agreed with Michele (2026-10-15)

This replaces Claude's earlier proposal (files by label, shared files, a
"fixed / your rules can change this" badge): Michele wasn't convinced by the
labels. The list of rules above stays useful as a map of where each rule
sits today; the table of labels and the questions above are not the plan.
Also reversed: "one shared file for the rules the Planner and the Author
share" (2026-10-14). Each agent gets its own parts.

### Decided

**The split ("Mix A").** Each agent's instructions become separate files,
and the app shows exactly those files as its parts: it keeps no list of its
own, so adding a file adds a part. The same "the repo matches the app" idea
will spread to the rest of the app.

- Short kinds of rule are one file each: `job.md` (the job, the output
  format and its worked example, the tools), `teaching.md`,
  `question_style.md`, `talk.md`, `remembering.md` (remembering and
  reporting).
- The STACK know-how, the biggest part, is a `stack/` folder split by
  question part where it is long enough to need it.
- **Author** (settled on the step 1 preview, `docs/author_split_preview.md`):
  Job, Teaching choices, Writing style, then STACK: Question text,
  Question variables (Maxima and randomisation merged, Michele), Inputs,
  Grading, Tests. A rule mixing a teaching choice with its STACK how is cut
  in two, the STACK half worded to stand alone; the Author also gets "use
  only what the course has taught" (house rule 1.5).
- **A part is a file, and its file name is its name** (shown by the app,
  used as the part's heading in the prompt); a number at the start sets
  the order and isn't shown (`2_teaching_choices.md`); a folder groups
  parts (`stack/`). Adding a part is adding a file.
- **Planner:** `job.md`, `teaching.md`, `talk.md`, `stack.md`,
  `remembering.md`.
- **Concierge, Retriever:** only the parts they have (mostly `job.md`; the
  Concierge also `talk.md` and `remembering.md`).
- **Pedagogy per agent:** the Planner's and the Author's `teaching.md` are
  separate; they may start alike and can diverge.
- The parts the code fills in today (the Author's worked example and input
  options, the Planner's sheet names) become editable too; the code checks
  an edited example can still be read.

**Shown and edited.** The Rules page's "Everyone" tab goes. An **Agents**
page in the top bar shows each agent: its parts, then its model and effort
(moved from Settings). Every part can be edited personally, for use in the
person's own app only, with back to default, download and upload. Changing
a part for everyone is an issue or PR to the main repo (`report_problem`
already does this); once merged it is everyone's default.

**My rules** get a dropdown: All banks, or one bank. Rules for one bank are
the person's own, kept on their computer.

**A bank's own files** change through pull requests (today: a commit
straight to main). Who merges one: open.

**The order of the layers** is the person's own setting, changed by drag
and drop. Default, first to last (the last wins where two disagree): the
app's defaults; the bank's files; My rules for all banks; My rules for this
bank. The more specific and the more personal, the later. The Planner still
says so the first time two disagree.

**Agents may edit anything.** A change to a bank's shared file says so
plainly, in the chat and in the PR ("This changes a file shared with
everyone on ‹bank›"). Claude's recommendation, to confirm: keep today's
check that a bank change needs the person's own words.

**Documentation** (cheat-sheets and docs) is shown on the Agents page too:
edited by hand or by the agents, sections added or switched off, back to
default, download and upload.

**Not now:** a note when a default changed since the person edited it
(after the web app); sharing one person's useful edits with everyone
("variants", later).

### Steps

1. Preview: the Author's real text cut as Mix A, for Michele to read
   (`docs/author_split_preview.md`). Nothing the agents see changes.
2. Concierge, Planner and Retriever into files; the agents receive exactly
   today's text, checked by tests. No wording changes.
3. The Author into files, `AUTHORING_RULES.md` folded in. Where a rule's why
   and how separate, Claude drafts and Michele edits the wording, with an
   old→new check. Its Trieste section moves to that bank's rules (a bank
   commit: ask first).
4. The code-filled parts become files, with their checks.
5. The Agents page: parts with edit, back to default, download and upload;
   personal copies; model and effort moved in; "Everyone" removed.
6. Banks: the bank's files through PRs; My rules per bank; the order of
   the layers.
7. Documentation on the Agents page.
8. The remember tool reaches the new parts.
9. One short live test (about $0.20–0.50 on Grok), with Michele's go.

Steps 2–4 are about one session; 5, 6 and 7 about one each. No ultracode:
the steps run in order and touch the same files. One independent review
after steps 5–7. Then the pipeline's quality (TODO.md, "Next, in this
order").
