---
description: "How to get questions from your bank into a Moodle course: Download for Moodle gives one file, which you import on your Moodle's import page."
---
# Get questions into Moodle

The app never connects to [Moodle](../glossary.md#moodle). It gives you a file of questions, and you import that file on your own Moodle's import page.

```mermaid
flowchart LR
  Bank[Your bank] --> Download[Download for Moodle] --> File[One Moodle XML file] --> Import[Your Moodle's import page]
```

1. **Choose what to download.** Each of these has **Download for Moodle**:
    - one question: on [its page](../pages/question.md), or in [the editor](../pages/editor.md), where it gives the question as it is in the form;
    - some questions: tick them on [Questions](../pages/questions.md);
    - a category, or the whole bank: the **Download for Moodle** menu at the top of [Questions](../pages/questions.md);
    - the questions of a quiz: on [its page](../pages/quiz.md) (see [Make a quiz](make-a-quiz.md));
    - the questions of a finished batch: **Download all for Moodle** on [its page](../pages/batch.md).
2. **Press Download for Moodle.** Your browser saves one Moodle XML file, the questions' categories kept, every setting written out. For questions you brought in from Moodle, the window that opens says how many go back as they came in, and shows line by line what is different in the others.
3. **Open your import page.** The message after the download has **Open your import page ↗** once the page is set in [Settings](../pages/settings.md) › Moodle (with several Moodles, a link for each, by its name); in the desktop app, **Set your import page** takes you there.
4. **Import the file in Moodle**: **Question bank › Import › Moodle XML**, then choose the file.

Everywhere but the editor, a download takes the bank's version of each question: a [draft](../glossary.md#draft) stays out until you **Add to bank**.

We tried it: 150 questions went into a real Moodle (4.5, with STACK 4.15) from files made this way, ran there, and came back the same. Still, on your own Moodle import one question first, and try it as a student.

Each import makes new copies in Moodle, so import a file once per course.

## A bank linked to Moodle

A bank [linked to Moodle](../glossary.md#linked-to-moodle) reaches its course through Moodle's gitsync plugin, synced with gitsync's own tool, not through this app: a question you add to the bank reaches Moodle the next time the bank is synced. Download for Moodle is then only for another course.

## See also

- [Moodle and this app](../concepts/moodle.md)
