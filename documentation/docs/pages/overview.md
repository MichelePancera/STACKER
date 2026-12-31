---
description: "A bank's Overview, what choosing a bank opens: its description (which you can edit), its figures, questions by category, its settings (the STACK version of your Moodle, where feedback shows, whether Add to bank asks community or private), a year of activity, its latest changes and the people who work on it."
page: overview
---
# A bank's Overview

The **Overview** is a [bank](../glossary.md#bank)'s main page. The bank's name at the top left opens it, and so does choosing a bank with **▾** beside the name. When the app starts, it opens the Overview of the last bank you used.

## What it shows

- **The bank's name** and **On GitHub ↗**, with "Synced with Moodle" on a bank [linked to Moodle](../glossary.md#linked-to-moodle).
- **What would you like to do?**, there from the first moment, while the bank is still being read. Once you have an AI key: pick [how it should work](../concepts/assistants.md#the-four-ways-to-work), write what you want in your own words and press **Ask**. It opens the chat beside the page with your words as the first message, and the [Guide](../concepts/assistants.md) does it: writes a question, finds one, checks one, or answers. While the chat is open the box makes room for it, with **Write to the Guide**; **Your last conversation** opens the one before. A line under the ways to work says about what a question costs, and with which model. **one question**, **three, easy to hard** and **what is missing here** fill it with an example; nothing is sent until you press **Ask**. Drop an exercise sheet, a chapter or a photo in the box (or use the paperclip) and say what you want from it. With **Careful** or **Small steps**, **Show me the plan first, and wait for me** stops before anything is written.
- **Are they all right?** takes its place while there is no AI key: STACK checks the whole bank or a category for free, and [the report](analysis.md) says what to fix.
- **Three other ways to make questions**, under the box: **Several together** ([a set or a quiz](set.md), written side by side), **From a document** ([an exercise sheet](document.md), whose exercises you choose from) and **Write it myself** ([the form](blank_question.md), free and without AI).

The first time, a line above the box asks **Have you written STACK questions before?** The answer decides how much of a question's form you see at first; **Settings › Display** changes it.

Below the box there are five lines, each with a few words on what is inside. Click one to open it.

- **About this bank**: the bank's description. It is the bank's README file, the same one GitHub shows on the bank's page, so everyone who opens the bank sees the same description.
- **Questions by category**: a bar for each top category, the most questions first. Pointing at a bar lists its subcategories. A bar opens [the bank's questions](questions.md) with that category shown.
- **Who sees these questions**: where the questions are kept and who can read them: your colleagues, your students, the AI, the STACK server and everybody else; and, for a bank on this computer only, how to keep a copy elsewhere. Its line says the short of it before you open it.
- **Settings**: the bank's own settings, the same for everyone who uses the bank (they are kept in the bank, on GitHub):
    - **STACK version on your Moodle**: the version of STACK on the Moodle the bank's questions go to, or **Not set**. Every question saved in the bank, and every file from **Download for Moodle**, carries it. It matters because Moodle runs a question's [question tests](../glossary.md#question-tests) only when the question carries its STACK version; from STACK 4.15 its other checks report a question without one too. It also decides how detailed those tests can be: from STACK 4.13 a test checks every [answer note](../glossary.md#answer-note) on the way through the marking, before that only the last one. When the bank holds questions exported from your Moodle, a line under the list says which version they carry and how many do, with a button to use it. To find the version yourself, ask your Moodle's administrator, or see [STACK's testing page](https://docs.stack-assessment.org/en/STACK_question_admin/Testing/).
    - **Feedback for each part**: **Next to its answer box** (each part's feedback right under the part the student answered) or **All together after the question** (every part's feedback in one place, below the whole question).
    - **New questions at Add to bank**: **Ask each time** (the usual: the first time a question goes in, Add to bank asks whether it is a [community](../glossary.md#community-question) or a [private](../glossary.md#private-question) question, with Private picked), **Always private** (a question already shared stays shared) or **Always community** (every question added goes to the open bank too, with its description, without asking; a line beside **Add to bank** says so). Like the other settings it is the bank's, for everyone who adds to it.
- **This bank so far**: since when it exists, how many changes this year and how many people, and inside:
    - **Four figures**: how many questions (and in how many [categories](../glossary.md#category)), how many [versions](../glossary.md#version) in all, how many questions have a [draft](../glossary.md#draft) open (with **See In progress**), and how many changes reached the bank this year.
    - **Activity**: the last year as a calendar, one square a day. The darker the square, the more changes reached the bank that day. Pointing at a square says how many, and on which day. Above it: how many changes, on how many days, and the busiest month.
    - **Latest changes**: the last changes to the bank, newest first, with who made them and when.
    - **People**: who changed the bank most this year, with how many changes each.

## Buttons

- **See the questions**, while there is no AI key: opens [the bank's questions](questions.md).
- **Analyze**: asks which questions, the whole bank, a category or a quiz, and opens [the analysis](analysis.md), which fills in at once. It says about what the AI's part will cost. Untick "Have the AI try answers" for STACK's check alone, which is free. **What should they cover?** takes a syllabus or a level, for what is missing. Your earlier analyses are listed there.
- **Bring in from Moodle**: your own questions from a Moodle XML file, [analyzed](analysis.md) as they arrive.
- **Download for Moodle**: the same menu as on [Questions](questions.md): all questions, one category, and your Moodles' import pages.
- [Quizzes](quizzes.md) and [Your materials](materials.md) open from [the bank's questions](questions.md), one click away on **Questions**.
- In a bank with no questions yet, **Bring in from Moodle** comes first, then [**From a document**](document.md), **Write it with the AI** and **Write it myself**.
- **Edit**, on About this bank (or **Write a description** when there is none yet): the description becomes a text box. You write it in Markdown: `# a heading`, `**bold**`, `- a list`, `[a link](https://…)`. **Save** puts it in the bank, on GitHub, in your name. **Cancel** leaves it as it was.

- **Save**, under Settings: puts the settings in the bank, on GitHub, in your name. It works once you change something. **Use STACK …** picks the version found in the bank's questions; **Undo changes** goes back to the saved settings.

If someone else saved the description after you opened it, yours isn't saved: copy your text, reload the page to see theirs, then add yours again. The same holds for the settings: **See their settings** shows what they saved, and you choose again. Saving needs permission to change the bank on GitHub.

## Next

Open the bank's questions with **Questions** in the top bar: [The bank's questions](questions.md).

## See also

- [Banks and versions](../concepts/banks-and-versions.md)
- [Every page](index.md)
