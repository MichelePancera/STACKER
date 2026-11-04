---
description: How to write a question with the AI, step by step. You describe it, agree a plan with the Planner, Build it, review the draft and its marks, then Add to bank, and you can step in by hand at any point.
---
# Write a question with the AI

The Planner agrees a [plan](../glossary.md#plan) with you, the AI author builds the question in STACK, and the two students and the Planner review it with you. You need an AI key. Only the messages to the AI cost money.

```mermaid
flowchart LR
  Plan --> Build --> Review --> Bank[In your bank]
  Review -- Ask for changes --> Build
```

1. **Start.** Click **+ New question** in the top bar and choose **Write it with the AI author** ([New question](../pages/new_question.md)). You can also click **Write it with the AI** on an empty bank, or ask for the question in the chat.
2. **Describe it.** Write it as you would to a colleague. You can attach a photo of a paper exercise, or a file from [Your materials](../pages/materials.md). Choose its **Category**, then click **Start planning**. The app makes a [draft](../glossary.md#draft) and opens [Writing with the AI](../pages/conversation.md).
3. **Agree the plan.** The Planner asks what's unclear. Answer in the chat beside the page. When the page says "The plan is ready", read the plan card. To change the plan, reply in the chat, or use **Edit the plan** to change it by hand ([A plan](../pages/plan.md)).
4. **Build it.** Click **Build it** on the plan card. The AI author writes the question, and STACK checks every attempt. You can leave the page while it builds, or send a note to the AI author or the Planner.
5. **Review.** Once the draft passes STACK, the Tricky student and the Typical student try it blind. Then the Planner reviews it with you:
    - for each answer whose mark differs from the plan's, answer **Should this answer get full marks?** with **Yes** or **No**;
    - for each thing the students found, accept the Planner's verdict or overrule it with **It's a real problem** or **It isn't**;
    - try the draft yourself in the preview.
6. **Decide.** Choose **Add to bank**, **Ask for changes** (another build), **Keep as a draft** or **Discard this draft**.
7. **Into Moodle.** After **Add to bank**, the Next bar offers **Download for Moodle** ([Get questions into Moodle](get-into-moodle.md)).

!!! note "You decide"
    Three steps are yours: agreeing the plan, each mark in the review, and whether the draft goes in. **Add anyway** puts a question in even though its own tests fail. Only you can choose it.

## What the app checks for you

- STACK checks every build. A draft appears only once it passes.
- The build tries answers along each route of the marking: the model answer in several forms and the mistakes the marking tests for. The ones that get the same mark on every [variant](../glossary.md#variant) it tries become [question tests](../glossary.md#question-tests). The Planner is told which routes no test reaches.
- The two students try every draft that passes STACK, and the Planner judges each thing they find.
- **Add to bank** stays off while a mark is wrong or a finding stands as a real problem. Before adding, STACK runs the question's own tests on every variant the check tries.

## Stepping in

At any point you can reply in the chat, edit the plan, or use **Edit by hand** on the draft. **Stop** in the top bar stops the assistant, and **Finish later** leaves a conversation that waits for you. The draft keeps what was saved. Later, find it in **To do › In progress** and click **Carry on with the AI** on its page.

## See also

- [The assistants](../concepts/assistants.md), [Costs and AI keys](../concepts/costs-and-keys.md)
- [Change a question](change-a-question.md)
