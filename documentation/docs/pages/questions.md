---
description: The bank's questions page, what Questions in the top bar opens. It covers Bring in from Moodle, Download for Moodle, Waiting for you, the list by category, search, ticking questions to download, quiz, move or delete them, and the empty bank's start card.
page: questions
---
# The bank's questions

This page lists every question in your [bank](../glossary.md#bank). **Questions** in the top bar opens it, in the last bank you used, and so does a category on the bank's [Overview](overview.md).

![The bank's questions, grouped by category, with Waiting for you on top and a Status column showing open drafts and version counts.](../assets/screens/questions.png)

## What it shows

- **The bank's name**, with on the right:
    - **Your materials** ([Your materials](materials.md));
    - **Quizzes** ([Quizzes](quizzes.md));
    - **Bring in from Moodle**: questions from a Moodle XML file, into this bank ([below](#bring-in-from-moodle));
    - **Download for Moodle**, a menu: **All questions** first, then each [category](../glossary.md#category) with its count (its subcategories included), and **Open your import page ↗** once it is set in [Settings](settings.md) › Moodle (in the desktop app, **Set your import page** until then); with several Moodles, each one's import page by its name. Choosing one downloads one file; a dialog then says how to import it. In a bank [linked to Moodle](../glossary.md#linked-to-moodle), the menu says its questions reach your course through gitsync's own tool, so a download is for another course.
- **Waiting for you**, only when something waits for you. It shows at most two lines, then **See all n in In progress →** for the rest. A line can say:
    - the question this tab's chat is writing with the AI is ready for your review, or its plan is ready to build (**Open it**);
    - a [batch](../glossary.md#batch) is paused, ready to start, or has plans to approve or questions to review (**Open the batch**);
    - one of your [drafts](../glossary.md#draft) is not in your bank yet (**See it**);
    - a question has only its plan so far (**Carry on with the AI**);
    - an issue is assigned to you and has no open drafts (**Start working on this**);
    - a quiz draft is waiting (**Finish it**).

    Several lines of the same kind become one, with **See them**.
- **Search and Category.** The search box finds questions by title, ID number or tag. The **Category** menu shows one [category](../glossary.md#category). Beside them: when the list was last read from the bank ("read 3 min ago"), and **Read the bank again**. The list read last time shows at once, even after the app was closed, while the bank is read again in the background.
- **The list**, grouped by category. A folded category shows how many questions it holds and its first two titles. A bank with only one category opens it. The columns are:
    - **Question**: the title (it opens [the question](question.md)) and its tags. **6 variants** says its numbers change from student to student; **random, no variants deployed** says they change and nobody has chosen which versions students get;
    - **ID number**;
    - **Status**: a green tick when STACK has checked the question as it stands: hollow, on some of its [variants](../glossary.md#variant) or with its own tests only; full, on all of them, with the usual answers tried (when, and on how many, on hover). **Look at this** when STACK found something wrong: it opens an [analysis](analysis.md) of that question. No tick means not checked yet; a question that changes loses its tick (a new name or tag is no change). The ticks come from every check: an analysis, **Add to bank**, a question just built, and [the checks made while you're away](settings.md#stack). They say it works in STACK, not that it is a good question. Then, when the version in the bank is the one that went in with **Add to bank**, **AI reviewed** if the AI had reviewed it or **No AI review** if a person put it in without (when, on hover), **Changed since review** when it was changed after that (on GitHub, in Moodle, or by an assistant outside a review), **Never reviewed** when no review is kept for it (every question from before 11 November 2026); **Draft open** when a draft of it isn't in the bank yet (it opens the draft); and **v3** for three [versions](../glossary.md#version) in the bank. The review is only shown: nothing is refused for it;
    - **Changed**: the date, when the bank knows it.
- **Tick boxes** on each question and each category. A category's box shows a dash when only some of its questions are ticked.

### An empty bank

A bank with no questions shows "Your bank has no questions yet." instead of the list, with **Write it with the AI** (the filled button only when an AI key is set up), **Write it myself** and **Tell the chat what you need**. The last one opens the chat with the cursor in its box. If the chat is already busy with another question, the page says so and offers **Open it**.

## Buttons

When you tick questions, a bar says how many are ticked and offers:

- **Download for Moodle**: all the ticked questions in one file, with their categories. A dialog then says how to import it into Moodle (**Question bank › Import › Moodle XML**) and links to your import page, if you have set one. See [Get questions into Moodle](../tasks/get-into-moodle.md).
- **Make a quiz from these**: opens [New quiz](new_quiz.md) with these questions already in it.
- **Improve**: looks for what could be better in the ticked questions, up to 40 at a time, and puts right what you leave ticked. See [Improve](analysis.md#improve-one-question-or-a-few).
- **Print**: the ticked questions as a sheet of paper, with lines to write on. **Other numbers** gives another version, a tick adds the answers on a page of their own, and **Print or save as PDF** opens your browser's print window. A sheet the Guide makes has its own words (Name, Date, Answers) in the questions' language. Click the title to change it.
- **Tags…**: put tags on all of them at once (several are separated by commas), or take some off. The search finds questions by their tags.
- **Move to…**: choose another category, or **A new category…** (a slash puts one category inside another, as in "algebra / linear equations"; letters, numbers, spaces, - and _). The app checks first and lists every reason the move can't be done before you confirm. The move goes into the bank's history as one change, and each question keeps its versions.
- **Delete…**: removes the questions from the bank for everyone who works on it, and from downloads for Moodle. After **Delete it**, the dialog closes at once and you can carry on: the questions stay in the list, greyed, with "Deleting…", until they are gone (a closed category says "Deleting 2…" on its line). Deleting from a question's own page brings you back here, where it shows the same way.
- **Clear**: unticks them all.

Moving and deleting change the bank on GitHub for everyone, so they can take a few seconds. If GitHub doesn't accept the change, the app says "The change waits In progress", with a link to the change on GitHub. If a delete fails, the questions come back to normal and the page says "Nothing was deleted", and why.

**Deleted questions**, under the list: what was taken out of the bank, the last first, with who did it and when. **Bring it back** puts a question back as it was, for everyone.

!!! note "You decide"
    **Move to…** and **Delete…** change the bank at once, for everyone, with no draft first. Each dialog shows what will change and waits for you to confirm.

### Bring in from Moodle

For a file Moodle exported, or one an AI chat or a colleague gave you. Choose the **Moodle XML file**: the dialog lists its questions, and says which ones aren't STACK questions and stay out.

- **Add** puts the ticked ones in your bank as one change, in the category you choose. If you leave the category alone, each keeps the one the file gives it.
- **with 1 picture** says that the question's picture is in the file; when it isn't, its name is given: export the question again from Moodle with its files. When the questions end in different [categories](../glossary.md#category), each says where it goes and why.
- **Already here** marks a question your bank has, the same: it stays out. **New version** marks one you changed in Moodle since: **What changes in your bank’s one** shows the lines before and after; it takes the place of the one here, which stays in the question's versions. **Make copies of those already here** brings them in as second questions.
- In the list, what you brought in says **Just added** until you close the app, and its categories are open. So does a question you just wrote.
- **Then analyze them**, ticked unless you change it: [the analysis](analysis.md) of what you brought in opens and fills in.
- Up to twelve questions are checked by STACK in the dialog itself, for free. For one that doesn't pass, the dialog shows what STACK says, with **Put it right with the AI**: the Guide mends it and shows it to you as a draft.
- **Not tried** means STACK didn't answer, so nothing is known about that question. Press **Try again**, or add it all the same.

You can also attach the file in the chat and say what you want done with it.

## Next

- Open a question to see it, try it as a student, or change it: [A question](question.md).
- **+ New question** in the top bar starts a new one: [New question](new_question.md).
- What isn't finished is in [In progress](drafts.md), and what people asked for in [Issues](requests.md).

## See also

- [Write a question with the AI](../tasks/write-with-ai.md), [Write a question by hand](../tasks/write-by-hand.md)
- [Make a quiz](../tasks/make-a-quiz.md)
- [Banks, drafts and versions](../concepts/banks-and-versions.md)
