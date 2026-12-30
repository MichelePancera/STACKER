---
description: How to write a question with the AI, step by step. You describe it, click Make the question, try what comes back, then Add to bank. You can agree the plan first, and step in by hand at any point.
---
# Write a question with the AI

You describe the question; the app plans it, writes it, tests it with STACK and lets two practice students try it. You need an AI key. Only the messages to the AI cost money.

In a hurry? Pick **Quick** on [New question](../pages/new_question.md), or ask in the chat: it is written at once and STACK checks it, without a plan; the practice students try it afterwards, while you look ([Ask the Guide](../concepts/assistants.md#ask-the-guide)). The steps below are **Careful**'s.

```mermaid
flowchart LR
  Describe --> Made[Written and tested] --> Try[You try it] --> Bank[In your bank]
  Try -- Ask for changes --> Made
```

1. **Start.** Click **+ New question** in the top bar and choose **One question** ([New question](../pages/new_question.md)). You can also click **Write it with the AI** on an empty bank, or ask for the question in the chat.
2. **Describe it.** Write it as you would to a colleague. You can attach a photo of a paper exercise, or a file from [Your materials](../pages/materials.md). Choose where it goes in your bank, and pick **Careful**.
3. **Make the question.** Untick **Show me the plan first, and wait for me** if you want only the finished question. The app makes a [draft](../glossary.md#draft), opens [Writing with the AI](../pages/conversation.md) and works by itself, usually for 3 to 10 minutes. It decides what you left out and says so in the plan. What the practice students find wrong it fixes, at most twice. You can leave the page.
    - With **Show me the plan first, and wait for me** ticked, nothing is written until you agree the plan. The Planner asks what's unclear. Answer in the chat beside the page. When the page says "The plan is ready", read the plan card. To change the plan, reply in the chat, or use **Edit the plan** to change it by hand ([A plan](../pages/plan.md)). Then click **Build it**.
    - While it is being written you can send a note to the AI author or the Planner. If you write to the Planner before that, the plan is yours again: it waits for your **Build it**.
4. **Review.** The Tricky student and the Typical student have tried it blind, and the Planner says what it thinks:
    - for each answer whose mark differs from the plan's, answer **Should this answer get full marks?** with **Yes, the question is right** (the test changes, not the question) or **No, fix the marking**;
    - for each thing the students found, accept the Planner's verdict or overrule it with **It's a real problem** or **It isn't**;
    - try the draft yourself in the preview.
5. **Decide.** Choose **Add to bank**, **Ask for changes** (another build), **Keep as a draft** or **Discard this draft**.
6. **Into Moodle.** After **Add to bank**, the Next bar offers **Download for Moodle** ([Get questions into Moodle](get-into-moodle.md)).

!!! note "You decide"
    Two things are always yours: each mark in the review, and whether the question goes in. The plan is yours too when you ask to see it first. **Add anyway** puts a question in even though its own tests fail. Only you can choose it.

## What the app checks for you

- STACK checks every build. A draft appears only once it passes.
- The build tries answers along each route of the marking: the model answer in several forms and the mistakes the marking tests for. The ones that get the same mark on every [variant](../glossary.md#variant) it tries become [question tests](../glossary.md#question-tests). The Planner is told which routes no test reaches.
- The two students try every draft that passes STACK, and the Planner judges each thing they find.
- **Add to bank** stays off while a mark is wrong or a finding stands as a real problem. Before adding, STACK runs the question's own tests on every variant the check tries.

## Stepping in

At any point you can reply in the chat, edit the plan, or use **Edit by hand** on the draft. **Stop** in the top bar stops the assistant, and **Finish later** leaves a conversation that waits for you. The draft keeps what was saved. Later, find it in **In progress** and click **Carry on with the AI** on its page.

## See also

- [The assistants](../concepts/assistants.md), [Costs and AI keys](../concepts/costs-and-keys.md)
- [Change a question](change-a-question.md)
