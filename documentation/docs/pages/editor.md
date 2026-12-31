---
description: The editor, where you change a question by hand in a form laid out like Moodle's, with the preview beside it. It covers Check with STACK, Save draft, Add to bank, the form's sections, the marking tree and the question tests.
page: editor
---
# The editor

The editor is where you change a question by hand, in a form laid out like Moodle's, with the student preview beside it. **Edit** on [a question](question.md) opens it. No AI runs here, and nothing is saved, sent or charged until you press **Save draft** or **Add to bank**.

![The editor: the form's folded sections on the left, the preview beside it, and Add to bank as the filled button in the head.](../assets/screens/editor.png)

## What it shows

- **The head**:
    - **Done editing**;
    - the title, with a pencil to **Rename** the question, and a badge such as "Editing version 3, the current one", "Your edit · not saved yet" or "Draft · not in your bank yet";
    - how many sections you changed, with **All back to last save**;
    - on the right, how it stands: **Runs in STACK** once STACK has drawn it in the preview, then **Checking…** and **Checked, ready to add**, when every question test went as expected; or **STACK can't show it**, **Doesn't build**, or **STACK's check fails: see why**. With the preview hidden it says **Builds**: STACK hasn't been asked.
- **The road**, once STACK has checked it: Write → Check with STACK → In your bank.
- **The form**, with every STACK field, in Moodle's order (below), or only the text and the answers: what students read, the right answer that marks it, what each kind of answer is told, the worked solution and the name. The first time you open the app it asks whether you have written STACK questions before, and opens questions that way; [Settings › Display](settings.md#display) changes it. **Show all the fields**, over the short one, shows the rest for this visit.
    - In the short one, a message is there for each answer the marking tells apart; **A message for a wrong answer** adds the missing one. Under **What STACK says above each message** you can change "Correct answer, well done." or say nothing. Leave what is in `[[ ]]`, `{@ @}` and `\( \)` as it is: the answer boxes, the numbers that change and the maths. The marking stays as it was.
- **Own window**, at the top right of the form, of the preview and of the chat: moves that one to a window of its own, beside this one or on another screen. They stay in step. **Bring the form back**, or closing its window, puts it back.
- **Every field**, in Moodle's order. Each section is folded and shows a summary, and each has its own **Undo** and **Back to last save**. A dot marks a section you changed but haven't saved. The sections:
    - **Question variables**: Maxima code that picks each student's numbers and works out the answers ([Question variables](https://docs.stack-assessment.org/en/Authoring/Variables/));
    - **Question text**: typing `[[input:ans2]]` adds an answer box ans2 below, and `[[feedback:prt2]]` adds a tree ([CASText](https://docs.stack-assessment.org/en/Authoring/CASText/));
    - **General feedback** and **Question note** ([Question note](https://docs.stack-assessment.org/en/Authoring/Question_note/));
    - **Input: ans1**, one for each answer box ([Inputs](https://docs.stack-assessment.org/en/Authoring/Inputs/));
    - **Potential response tree: prt1**, one for each tree, covered below;
    - **Multiple tries**: the [penalty](../glossary.md#penalty) for each wrong try;
    - **Question tests**, covered below;
    - **General**: the question's name and its default mark;
    - **Options**: settings for the whole question, such as the shape of matrix brackets, the multiplication sign and the decimal separator, and the words students see after a try, such as "Correct answer, well done.";
    - **Tags** (with commas between), **Question description** (only teachers see it), **Specific feedback**, and **Deployed variants**: the seeds of the variants students get, as 1, 2, 3 or 1-10; none means a random one for each student. To leave out one you don't like, open **Its variants, side by side** under the preview and press **Leave it out**. The **ID number** is in **General**.
- **The preview**, "Preview · follows your edits": the question as a student sees it, built from the form as it stands. When your edit doesn't build, it shows your last edit that did, and why.

### A potential response tree

A [potential response tree](../glossary.md#potential-response-tree) is how STACK marks an answer: a chain of tests, each giving a score and feedback ([Potential response trees](https://docs.stack-assessment.org/en/Authoring/Potential_response_trees/)). Each tree's section has:

- the tree's settings: **Question value**, **Auto-simplify**, **PRT feedback style** and **Feedback variables**;
- a drawing of the tree. True branches are solid green with T, false branches dashed red with F. A [node](../glossary.md#node) that nothing leads to is hatched;
- a table of its nodes. Click a node to open it: **Description**, **Answer test** ([Answer tests](https://docs.stack-assessment.org/en/Authoring/Answer_Tests/)), **SAns**, **TAns**, **Test options**, **Quiet**, then for each branch **Mod**, **Score**, **Penalty**, **Next** and **Answer note**;
- **Add node** and **Delete this tree…**.

### Question tests

[Question tests](../glossary.md#question-tests) are answers STACK tries at every check, each with where each tree should end ([Testing](https://docs.stack-assessment.org/en/STACK_question_admin/Testing/)). The table shows each test's **Description**, **Typed** and **Expected**. Click a test's number to change or delete it, and use **Add a question test** to add one. To make them from answers you try, open **Try several answers at once** under the preview, press **Mark them all**, then **Keep these as question tests**: each expects what STACK just said of it.

## Buttons

**Add to bank**, on the right, is the one that finishes. **Improve** is beside it, **Save draft** shows once you have changed something, and the arrow before them is **Download for Moodle**.

- **Check with STACK**: runs the question on STACK, on several variants, with every question test. It says "it builds, and its question tests run as expected", or lists what STACK found. **What it tried** opens a table: a row for each answer (your question tests, and the ones the build added), a column for each variant, and the mark each got. Press a mark to see what was typed, the way it took through the tree and what the student reads; one that isn't as the test expects is red, with a cross. **Its variants** opens the variants you deploy, each with its question note, and two that come out the same are said. A test that expects less than full marks but got a different mark is listed without failing the check. Nothing is saved.
- **Save draft** (or Ctrl+S): keeps your change as a [draft](../glossary.md#draft). Your bank's current version doesn't change until **Add to bank**, so colleagues and downloads still get it.
- **When the AI is on the draft**: on a question you are [writing with the AI](conversation.md), the filled button is **Send to the Planner**, in place of **Add to bank**. It saves your change on the draft, tells the Planner (it gets exactly what you changed) and opens the conversation, where its answer comes. While the AI author builds or the Planner is thinking, it waits, with "The AI is working on this draft. Send once it's your turn to reply" beside it, and so does **Save draft**; your edits stay in the form. **Open its conversation** goes there without sending anything.
- **Add to bank**: the filled button. While it can't add, the reason shows beside it: "Write the question text first", "Fix what doesn't build first", "Fix what STACK's check found first", "Nothing to add: no change from the bank's version", or "The Planner is still on this draft: add it from its review". STACK's check, on several variants and with every question test, runs by itself while you read, a few seconds after you stop changing things. Once it says **Checked, ready to add**, Add to bank doesn't check again; pressed before, it waits for that check. If a test fails, they are listed, with **Add anyway**. It asks once more when the question has no name yet, when the draft closes an issue, when someone else is working on it, or when the model answer isn't defined in Question variables. The first time a question goes in, it also asks whether it is a [Community question](../glossary.md#community-question) (it goes to the open bank too, with its description, so everyone's search can find it) or a [Private question](../glossary.md#private-question) (it stays in your bank), with **Private question** picked (**Community question** for a question that is one already), until you have answered **Private question** once in this bank, or the bank has a default for it ([Overview › Settings](overview.md)).
- **Improve**: looks for what could be better before it goes in, as on [the question's page](question.md#buttons). What you have changed is saved on a draft first. It needs an AI key.
- **Download for Moodle**, the arrow pointing down: the question as the form has it now, saved or not, once it builds.

!!! note "You decide"
    Nothing goes into the bank until you press **Add to bank** (or ask the Guide for it in the chat, which runs the same check), and **Add anyway** is yours alone. **Save draft** keeps your work without changing the bank.

An older version opened here says "Not the current version: Add to bank puts it back as it is.", and offers **Open it in your bank** instead of **Download for Moodle**. If you leave with unsaved changes, the app asks first: **Throw them away**, **Keep editing** or **Save draft**. **Add to bank** doesn't hold you: a small box in the corner of every page says the question is on its way, and tells you when it is in, or why it isn't. Go on working meanwhile.

Closed by mistake, or the computer went off? What you wrote and never saved is kept on this computer. Open the question again and it is back, still marked "not saved yet", under the line "What you wrote at 10:42 and never saved is back."; **Throw it away** takes it out. If a colleague changed the question in the meantime, the line names the parts to look at. A [plan](plan.md), a [new question by hand](blank_question.md) and a message half written in the chat come back too.

After **Add to bank**, a Next bar says "Done. In your bank as version 4." with **Download for Moodle**, **See what changed** (the lines that are different from the version before, and "Nothing else is different" when that is so), **Open it in your bank**, **Write another** and a way back to where you came from. In a bank linked to Moodle it adds that Moodle gets the question the next time the bank is synced.

Changed by hand and it has a description? Under the Next bar, one small AI call checks whether the description (its [plan](../glossary.md#plan), once it is in the bank) still fits your changes ("Checking whether its description still fits your changes…"). If a few words should change, it shows them, now and after, with **Apply** and **Leave it**. Nothing changes unless you press **Apply**, which is one change to your bank, made as you. Otherwise it says "Its description still fits your changes." With no AI key set up, it says the description wasn't checked. It runs only here, when the question goes in, never on **Save draft**.

## Next

- [Get questions into Moodle](../tasks/get-into-moodle.md), from **Download for Moodle**.
- Back to [the question](question.md), or a new one with **Write another**.

## See also

- [Write a question by hand](../tasks/write-by-hand.md), [Change a question](../tasks/change-a-question.md)
- [STACK in this app](../concepts/stack.md)
