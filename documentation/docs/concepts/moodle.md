---
description: "How questions get from the app into Moodle: a file you import yourself, quizzes as steps, and banks linked to Moodle through gitsync."
---
# Moodle

The app never connects to [Moodle](../glossary.md#moodle) and holds no Moodle password. You take what it makes into Moodle yourself, in one of two ways.

## A file to import

**Download for Moodle** makes a file Moodle's question import reads: one question, the questions you ticked, a category or the whole bank. **Open your import page ↗** opens your own Moodle's import page, once you have set its address in **Settings › Moodle**. If you import into several Moodles, or several courses, set each there: each import page is then offered by its name. There you choose the file and Moodle imports it.

- A download holds the bank's own version of each question. Drafts not in the bank yet aren't in it.
- Every question is stored with every setting written out, so Moodle's import never fills a gap with its own default.

```mermaid
flowchart LR
  Bank[Your bank] -- Download for Moodle --> File[A file]
  File -- Moodle's import page --> Moodle[Your course's question bank]
```

## Quizzes

Moodle can't import a quiz. A quiz's **Download for Moodle** gives you its questions as one file, and **Download the steps** gives you the steps to build the quiz in Moodle from them. See [Make a quiz](../tasks/make-a-quiz.md).

## A bank linked to Moodle

A bank can instead be kept in step with a Moodle question bank by Moodle's gitsync plugin, which a Moodle administrator installs. The app shows such a bank as [linked to Moodle](../glossary.md#linked-to-moodle) and works on it like any other, except that it doesn't move its questions; a question deleted here is offered for deletion at Moodle's next sync. Moving changes between the bank and Moodle is the gitsync plugin's job.

!!! note "You decide"
    When and where a question goes into your course. The app makes the file. Importing it is always your step.

## See also

- [Get questions into Moodle](../tasks/get-into-moodle.md)
- [Download for Moodle, on Questions](../pages/questions.md)
