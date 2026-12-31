---
description: "The + New question page. You say what question you want, or several together, pick how it should work (Quick, Careful, Small steps) and press Make the question; or write it yourself, from a text and its right answer. The same page, opened from Change with the AI, changes a question."
page: new_question
---
# New question

This page starts a question, or several together, with the AI or by hand. **+ New question** in the top bar opens it (the arrow beside it goes straight to one of the four ways, such as **Several together**), and so do **Write it with the AI** and **Write it myself** elsewhere in the app. **Change with the AI** on [a question](question.md) opens it too, to change that question.

![New question: One question, Several together, From a document or Write it myself, the box to describe it, How should it work with Quick, Careful and Small steps, and Make the question.](../assets/screens/new_question.png)

## What it shows

- **What do you want to do?**: **One question**, **Several together**, **From a document** or **Write it myself**, a short form (the text and its right answer) or all of Moodle's fields, with nothing charged. Above them, **Bring in from Moodle** takes questions you already have. Without an AI key the page says so and, in the desktop app, offers **Add an AI key**.
- **What question do you want?**: say it as you would to a colleague. What you leave out, the AI decides and tells you. You can attach a photo or screenshot of an exercise, or a PDF, Word or text file (or paste or drop one in the box), or pick a file from [Your materials](materials.md). An image is read into text, which you can correct: only that text goes to the assistant. A document joins your materials, for you only, and the assistant reads it there.
- **Where it goes in your bank**: its [category](../glossary.md#category). It starts at the one you last used for a new question in this bank.
- **How should it work?**: the way of working ([the four ways](../concepts/assistants.md#the-four-ways-to-work)). The one you picked last is picked again.
    - **Quick**: written at once, and STACK checks it. About a minute.
    - **Careful**: a plan, practice students who try it, a review. 3 to 10 minutes.
    - **Small steps**: like Careful, for small, cheap models: they fill in one short form, and code writes the question from it.
    - **More…**: Finest (the best question the app can make, slower and dearer), Ben Davies's way, and [pipelines](pipeline.md) of your own.
- **About what a question costs**, with the AI models that make it, under the ways to work. **Change** offers three choices, and every model behind them ([Costs and AI keys](../concepts/costs-and-keys.md#models-and-thinking-effort)).
- **Show me the plan first, and wait for me** (Careful and Small steps): ticked, the Planner asks what is unclear and shows you its [plan](../glossary.md#plan), and nothing is written until you press **Build it**. Unticked, it goes on by itself to the finished question.
- **From a document**: a file dropped in, or one of your materials. **What should it make?** is empty for the exercises in it, or says what you want instead; **Pages** says which, for a long one.
- **A line about the chat**, when something is going on in it: "Starting here ends your chat with the Guide." or "Your other question goes on in its own chat (it's in the top bar); this one starts in a new chat."

## Buttons

- **Make the question**: starts it, the way you picked. With Quick [the editor opens and fills in as the question is written](blank_question.md#while-the-ai-writes-it); it is then a [draft](../glossary.md#draft), for you to change or add. With Careful, [Writing with the AI](conversation.md) opens.
- **Make the questions** (Several together): opens [one page](set.md) where they are written side by side, and where you try them, change them and add them together. With Quick the writing starts at once; with Careful you see the list first. Small steps, and a pipeline of your own, make an [issue](requests.md) for the set and open [its batch's page](batch.md) instead.
- **Made before** (Several together): the sets you made last, to go back to.
- **Find the questions** (From a document): lists [the questions the document can give](document.md), for you to choose from. Nothing is written before that.
- **Put it right** (with a Moodle `.xml` file attached): STACK checks the question in the file, the AI puts right what stops it, and it opens as a draft. When only the place where STACK shows how it read an answer is missing (`[[validation:ans1]]`), it is put in without the AI and nothing else changes. If the AI changed more than you wanted, ask the chat to start again from your file.
- **Write it myself** opens [the form](blank_question.md) at once; **Make it with the AI instead**, on the form, comes back here. Nothing is saved until you press **Save draft** or **Add to bank** there.
- While a button can't start, it says why: "Describe the question first, or attach a photo of the exercise", "Wait until the image is read", or "Writing with the AI needs an AI key".

!!! note "You decide"
    You choose how it works, whether you see the plan first, and which photos and materials it gets. A question started with the AI goes into your bank only when you add it.

### Changing a question with the AI

Opened from **Change with the AI**, the page names the question and asks "What should change?". **Make the change** makes it the way you picked: with Quick a draft of it is changed at once, usually in under a minute; with Careful the practice students try the result too, and you can see the plan first. Your bank keeps its version until you add the draft. Without an AI key the page says "Changing it with the AI needs an AI key. You can change it by hand." and offers **Edit** and, in the desktop app, **Add an AI key**.

## Next

- With the AI: [Writing with the AI](conversation.md).
- Several together: [their page](set.md).
- By hand: [the blank form](blank_question.md).

## See also

- [Write a question with the AI](../tasks/write-with-ai.md), [Write a question by hand](../tasks/write-by-hand.md), [Change a question](../tasks/change-a-question.md)
- [Costs and AI keys](../concepts/costs-and-keys.md)
