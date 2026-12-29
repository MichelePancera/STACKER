---
description: "The quiz editor, laid out like Moodle's own quiz pages: the questions in slots with marks, page breaks, section headings and random picks, then the settings form and the overall feedback; saving makes a draft."
page: quiz_editor
---
# The quiz editor

The quiz editor changes a [quiz](../glossary.md#quiz) by hand. It is laid out like Moodle's own two pages for a quiz: its Questions page, then its settings form, in Moodle's words. Open it with **Edit** on [a quiz's page](quiz.md). A new quiz uses the same form: see [New quiz](new_quiz.md).

![The quiz editor: General, then Questions with numbered slots, marks, Add page break and the two add buttons, then the settings groups.](../assets/screens/quiz_editor.png)

## What it shows

- **The head**: "Edit “name”" and what saving does: "Saving makes a draft of your change. Your bank keeps the quiz as it is until you add the change." If the quiz already has a draft, saving adds your change to it.
- **General**: **Name** (renaming changes the name students see; the quiz's files keep theirs) and **Description** (optional).
- **Questions**: the **Total of marks** and the **Maximum grade**, then the slots in order. Each slot shows its number, its question and category, and its mark. On every slot but the first: **Requires the previous question to be answered first**.
  - Between slots: **Add page break** or **Remove page break**, and **Add a section heading here**. A heading has its box, **Shuffle** and **Remove heading**. Each new page shows "Page N".
  - A random slot: how many, **random from** a category (with **Include subcategories**) or "the whole bank", and how many questions it can draw from. Moodle never gives a random pick a question already in the attempt.
- **Settings**, in the order of Moodle's quiz form; a new quiz starts from Moodle's defaults:
  - **Timing**: **Open the quiz**, **Close the quiz**, **Time limit (minutes)**, and with a limit **When time expires** and the grace period;
  - **Grade**: **Grade to pass**, **Attempts allowed**, **Grading method**;
  - **Layout**: **Navigation method** (Free or Sequential); pages come from the page breaks above;
  - **Question behaviour**: **Shuffle within questions**, **How questions behave**, **Allow redo within an attempt**, **Each attempt builds on the last**;
  - **Review options**: a grid of what students see, and when;
  - **Appearance**: decimal places in grades and in marks.
- **Overall feedback** (optional): text shown at the end of an attempt for each band of grades, **From** … **up to** …. Bands must not overlap.

## Buttons

- The arrows and the bin on a slot move it up, move it down or remove it.
- **Questions from the bank**: choose a **Category** (or "All categories"), tick one or more questions (or **All N shown**), then **Add N questions**: they come in the order you ticked them. Questions already in the quiz aren't offered.
- **Random questions**: choose a category and **How many**, then **Add**.
- **A feedback band**: adds a band of overall feedback.
- **Save the change**: checks the quiz and saves it as a draft. If the check finds problems, they are listed and nothing is saved.
- **Cancel**: goes back where you came from. Leaving with unsaved changes asks first. If the window closes by itself, what you did is back when you open this page again, with **Throw it away** beside it.

!!! note "You decide"
    Which questions the quiz holds, their order, marks and settings are yours. Saving never puts the quiz in the bank: you add it from its page.

## Next

After saving, the quiz's page opens with a **Next** bar: "Your changes to “name” are saved in a draft, not in your bank yet.", with **Add to bank** filled.

## See also

- [Make a quiz](../tasks/make-a-quiz.md)
