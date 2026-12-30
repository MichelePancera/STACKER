---
description: "A quiz's page: its questions in order with their marks, its settings and overall feedback; Add to bank while it is a draft, Download for Moodle for its questions and the steps to build it."
page: quiz
---
# A quiz

A [quiz](../glossary.md#quiz) is a list of the bank's questions saved together, with its Moodle settings. Its page shows the quiz as Moodle will hold it. Open it from its name on [Quizzes](quizzes.md), from **Open the quiz** on [In progress](drafts.md), or after saving it in the quiz editor.

![A quiz draft: Add to bank filled under its name, then Questions, in order with each slot's page and mark, and its settings.](../assets/screens/quiz.png)

## What it shows

- **The head**: the quiz's name and description, then a line on where it stands, with its buttons:
  - in the bank: **Download for Moodle**, **Edit**;
  - "Draft · not in your bank yet.", or "Changes in a draft · your bank still has the version before them.": **Add to bank**, **Edit**, **Download for Moodle**;
  - "Change what's listed below in its editor first.": the quiz's check found something that keeps it from being built in Moodle, listed under "This quiz can't be built in Moodle as it is.", with **Edit**.
- **Questions, in order**: each slot with its page and mark, section headings (and "shuffled"), "Requires the previous question", and random picks such as "2 random questions from algebra and its subcategories". A question's name opens its page.
- **Settings**: the quiz's settings in Moodle's words. **Overall feedback**: the text shown for each band of grades.
- **Details**: its files in the bank and, for a draft, **On GitHub ↗**.

While the quiz has a draft, the page shows the draft's version.

## Buttons

- **Add to bank**: makes the draft the bank's version of the quiz. The quiz is checked first, and its problems are listed if it can't go in.
- **Edit**: opens [the quiz editor](quiz_editor.md).
- **Download for Moodle**: downloads the quiz's questions as one Moodle XML file, `<quiz>_questions.xml`. Then a message gives two steps, because Moodle can't import a quiz, only its questions:
  1. Import this file: **Question bank › Import › Moodle XML**, with **Open your import page ↗** or **Set your import page**.
  2. Build the quiz in Moodle by the steps: **Download the steps** gives `<quiz>_moodle_steps.txt`.
- **Print**: the quiz's questions as a sheet of paper, as on [Questions](questions.md), with what each one is worth. Random questions aren't on it: Moodle picks them for each student.

The steps file walks through Moodle's own pages in Moodle's own labels: import the questions, make the quiz, set each setting, then add each slot, page break and section heading. In the file, the questions sit in a category named after the quiz, each in a subcategory for its bank category, so each random pick has its own category to draw from. Each import makes new copies: import the file once per course.

!!! note "You decide"
    What goes into the quiz, and when it goes into the bank, are yours: a saved quiz stays a draft until you press **Add to bank**.

## Next

After **Add to bank**, a **Next** bar says "“name” is in your bank." with **Download for Moodle**. You can also change a quiz by asking in the chat; that makes a draft too.

## See also

- [Make a quiz](../tasks/make-a-quiz.md)
- [Get questions into Moodle](../tasks/get-into-moodle.md)
