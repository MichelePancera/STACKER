---
title: Feedback (validation states & feedback assembly)
summary: The five input validation states, how student feedback text is assembled, and the generic-feedback language strings.
covers: [maxima:commonstring]
source: on-demand/Authoring/Feedback.md
---

# Feedback — cheat sheet

STACK feedback is what's assigned from the established properties of an answer. (For *building* feedback see [PRTs](Potential_response_trees.md); this sheet is the display/validation side.)

## Input validation states
Before an input reaches a PRT it gets a status: **NULL** (never given / deleted), **new** (changed, not yet validated), **invalid**, **valid** (valid but unscored), **score** (available to PRTs). A PRT runs only when all its inputs reach `score`.
- "Student must verify" controls whether the student re-submits a displayed form (turn OFF for MCQ/selection). "Show the validation" controls whether the interpreted answer is echoed. Validation *errors* always show.
- Validity is mostly question-independent, but some [input options](Inputs/Input_options.md) affect it (e.g. *forbid floats*), and symbols like `i`, `j` change meaning by context.

## Each PRT returns three outcomes
1. numerical **score** (summative), 2. **text** for the student (formative), 3. **answer note** (evaluative/reporting). General feedback (worked solution) is fixed and student-independent — useful but not "feedback" in the strict sense.

## Student feedback text = concatenation of
- **Answer-test feedback** — many [answer tests](Answer_Tests/index.md) emit their own (suppress with the *quiet* option).
- **Bespoke feedback** — from each PRT branch.
- **Generic feedback** — from the final score: 0 → "Incorrect answer", 1 → "Correct answer, well done", else → "Your answer is partially correct".

## Localising generic feedback
Defaults pull from the language pack via `[[commonstring key="defaultprtcorrectfeedback"/]]` (also `...partiallycorrect...`, `...incorrect...`), plus a symbol block (`symbolicprtcorrectfeedback` — a green check, kept as a language string so it *can* be localised). If you override the default feedback and still want localisation, use STACK's built-in **`[[lang]]` blocks** (recommended over the Moodle multilang filter) — see [Languages](Languages.md).
