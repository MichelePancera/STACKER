---
description: "The Moodle page: Download for Moodle for all the bank's questions or one category, the link to your own Moodle import page, and the bank's quizzes."
page: moodle
---
# Moodle

The **Moodle** page is where questions leave the app for your course. Open it with **Moodle** in the top bar. The app never connects to [Moodle](../glossary.md#moodle): it gives you a file, and you import it on your Moodle's import page.

![The Moodle page: the Which questions menu with Download for Moodle and Open your import page, then the list of quizzes with New quiz.](../assets/screens/moodle.png)

## What it shows

- **Questions**: "This app doesn't connect to Moodle: you download a file and import it on your Moodle's import page."
  - **Which questions**: **All questions (n)** first, then each [category](../glossary.md#category) with its count, its subcategories included.
  - **Download for Moodle**, and the way to your import page.
  - "To download only some, tick them on Questions."
- **Quizzes**: each [quiz](../glossary.md#quiz) of the bank, marked **In your bank**, **Draft** or **Changes in a draft**, with **New quiz**. Moodle can't import a quiz, only its questions: a quiz's **Download for Moodle** gives you its questions, then the steps to build it in Moodle.

The file is one Moodle XML file with the questions' categories kept, and every question in it has all its settings written out, so Moodle's import fills nothing in with its own defaults.

## Buttons

- **Download for Moodle**: downloads the chosen questions as one file. A message then says "In Moodle: **Question bank › Import › Moodle XML**, then this file."
- **Open your import page ↗**: opens your Moodle's import page in your browser. It shows when the page is set in [Settings](settings.md) › Moodle.
- **Set your import page**: opens Settings › Moodle, in the desktop app, while no import page is set.
- **New quiz**: opens [New quiz](new_quiz.md).
- A quiz's name opens [its page](quiz.md).

### A bank linked to Moodle

In a bank [linked to Moodle](../glossary.md#linked-to-moodle), the page says its questions reach your course when the bank is synced with gitsync's own tool, not from this app. **Download for Moodle** is still there, but not as the filled button: it is for another course, since importing into the synced course again would make copies.

### An empty bank

"Your bank has no questions yet, so there's nothing to download", with **New question**.

## Next

Import the file in Moodle. To download a single question, use **Download for Moodle** on [its page](question.md); for some questions, tick them on [Questions](questions.md).

## See also

- [Get questions into Moodle](../tasks/get-into-moodle.md)
- [Make a quiz](../tasks/make-a-quiz.md)
- [Moodle and this app](../concepts/moodle.md)
