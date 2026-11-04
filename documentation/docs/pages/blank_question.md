---
description: The blank form that + New question › Write it myself opens. It shows what a new question starts with (one answer box, one marking tree, model answer ta1), how the first Save draft makes its draft, and Add to bank.
page: blank_question
---
# A new question, by hand

This is the editor's form for a question that doesn't exist yet. You reach it from **+ New question** › **Write it myself** › **Open the form**, or from **Write it myself** on a draft with nothing written in it. It works like [the editor](editor.md). This page covers only what is different.

![The blank form: the question text, Question variables, the answer box ans1 and node 1 open, with the line "Start with the question text and the model answer".](../assets/screens/blank_question.png)

## What it shows

- **The head**: the name you gave on [New question](new_question.md) (or "New question"), the badge "New · not saved yet", and the line "Start with the question text and the model answer: ta1, in Question variables."
- **A calm start.** Question variables, Question text, the answer box and node 1 are open. Nothing is red, and the form doesn't say whether STACK accepts it until your first edit or **Check with STACK**.
- **What the question starts with**, as a new STACK question in Moodle starts:
    - **Question text**: one answer box, ans1, and the place its feedback appears;
    - **Input: ans1**: an algebraic answer box whose model answer is `ta1`;
    - **Potential response tree: prt1**: one [node](../glossary.md#node) that compares ans1 with `ta1` using AlgEquiv, scoring 1 if true and 0 if false;
    - **Question variables**: empty. This is where you define `ta1`, for example `ta1: 2*x;` ([Question variables](https://docs.stack-assessment.org/en/Authoring/Variables/)).
- **The preview** beside the form, following your edits.
- The [category](../glossary.md#category) and name come from New question.

While `ta1` isn't defined, the page says "ta1 isn't defined yet: define it in Question variables, or write the model answer itself in the answer box and in node 1." A question with no text says "A question needs its text before it goes in your bank: write it in Question text."

## Buttons

The same as in [the editor](editor.md): **Check with STACK**, **Save draft**, **Add to bank** and **Download for Moodle**.

- **Save draft**: the first save makes the question's [draft](../glossary.md#draft) in your bank, and the page moves to that draft's own editor. Nothing is saved before it.
- **Add to bank**: adds the question straight away. STACK checks it first and runs its own [question tests](../glossary.md#question-tests) on every variant the check tries. The page then moves to the question's editor, with a Next bar.

!!! note "You decide"
    The question goes into your bank only when you press **Add to bank**. Until then you can leave it as a draft with **Save draft** and finish it later from **To do › In progress**.

## Next

After **Add to bank**, the Next bar says "Done. In your bank as version 1." with **Download for Moodle**, **Open it in your bank** and **Write another**.

## See also

- [Write a question by hand](../tasks/write-by-hand.md)
- [STACK's authoring guide](https://docs.stack-assessment.org/en/Authoring/)
