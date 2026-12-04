---
description: "A batch's page: an issue with several questions run together, one Planner each, with each question's stage, the plans to approve, the Coordinator's suggested changes and its chat."
page: batch
---
# A batch

A [batch](../glossary.md#batch) runs an issue's questions together: one Planner for each question, a few at a time, followed on one page, with the Coordinator keeping them in step. Open it with **Run as a batch** or **Open the batch** on [Issues](requests.md) or [an issue's page](request.md), from **Batches** on [In progress](drafts.md), or when the Guide hands an issue to the Coordinator in the chat.

![A batch not started yet: the Start the batch card with Where new questions go and Start with 2 questions, then each question's row marked Not started yet, and the Coordinator's card.](../assets/screens/batch.png)

## What it shows

- **The head**: "Issue #N · as a batch", the title, its state (**Not started**, **Running**, **Paused**, **Done**, **Ended** or **Abandoned**), how many questions, how many are in the bank, how many are at work out of the most at once, and where new questions go.
- **Batch plan**: what every question shares (level, notation, language, style), then a row for each question, "Q1 …", with its aim and, when the batch works from documents, its pages. The Coordinator writes it with you; every Planner reads it. It says whether you approved it, and which version it is. Under it, **Documents it works from**: the [materials](materials.md) the batch is based on.
- **Start the batch**, before it starts: starting makes a sub-issue for each question that has none, then a draft and a Planner for each. **Where new questions go** takes a [category](../glossary.md#category) of the bank, written with letters, numbers, spaces, _ and -.
- **Strips that need you**: the app restarted (with **Resume**), a question couldn't start (with **Try again**), the first build stopped before passing (with **Build the rest anyway**), and a line on whether the Coordinator's check of the final reviews has run.
- **Questions**, one row each:
  - "Q1." and its title, its sub-issue, whether it is a new question or changes one, and which question's plan it follows;
  - its stage, such as "Planning", "Waiting for your reply" (its Planner asked you something before writing the plan: open its conversation to answer), "Plan ready for you", "Building", "Ready for your review", "In the bank" or "Stopped", with how long it has been there and what its Planner is doing now;
  - **The Coordinator suggests**, when its check of the reviews proposes a change for that question.
- **The Coordinator**: what it does, with **Talk to the Coordinator**, or its chat in the column beside the list. It agrees the list and the batch plan with you, steers the Planners and answers "how is it going". Once every running Planner's plan is ready, it checks them against the batch plan and each other, and sends a Planner a change itself where they don't fit: at most two per question, and never to a Planner you are talking to (that one waits for you to send). Under it, how many checks it has made, and what it did. It can also press a question's **Build it** itself, when you ask or when the plan fits the batch plan and the plans it follows. With the Coordinator switched off on the [Assistants](pipeline.md) page, you run the batch from this page by hand.

The page shows no costs. The assistants' messages are billed to your AI key as usual.

## Buttons

- **Write the batch plan** or **Edit the batch plan**, then **Save the batch plan**: your own edit, onto the version you opened. If the Coordinator saves while you edit and you haven't typed anything, its version shows in place of the box. If you have typed, the page says a newer version came: **Show version N instead**, or **Save mine over version N**.
- **Approve the batch plan**: the version shown. It is also in the chat while you talk to the Coordinator: a strip above the message box with the plan folded and the same button. Either way the Coordinator is told, so you don't have to say it in the chat. An edit after it, yours or the Coordinator's, asks for your approval again. A batch with a plan starts only once it is approved.
- **Choose documents**, then **Use these documents**: the materials the batch works from. A scanned PDF has no text to read. Once the batch has ended (done or abandoned), its plan and documents are only shown, no longer edited.
- **The Coordinator checks the plans and sends the Planners its changes itself**: untick it, and its changes wait on each row for you to send.
- **Start with N questions**: starts the batch.
- **Approve selected** (the ticked plans) and **Approve all plans**: each approval starts that plan's build. The first approved plan builds alone, then the rest. A plan changed since the page showed it isn't approved; the page names it so you can look again.
- **Open Q1's conversation**, or **Review Q1** at its review: the question's own page with its Planner, where you talk to it, review the draft and press **Add to bank**.
- **Send to Q1's Planner** and **Send all suggestions**: pass the Coordinator's suggested changes on, as your request; the Planner builds the question again with them.
- **Start now**: starts a question waiting for the plan it follows, without it.
- **Hand back**: after you have talked to a question's Planner yourself, lets the Coordinator steer it again, while the question is still being made.
- **Carry on with the AI** (or **Carry on from their version**, when a colleague saved a newer draft): restarts a stopped question from its draft.
- **Add to bank again**: when an add stopped on an error; the draft is safe.
- **More › Abandon the batch…**: every Planner stops after its step. Tick **Delete their drafts** and **Close the sub-issues and issue #N as not planned** as you wish. A question already in the bank stays there.

How many questions run at once is set on the [Assistants](pipeline.md) page, under **For all assistants › Batches › Questions at once**.

!!! note "You decide"
    You approve the batch plan and each question's plan yourself, or let the Coordinator press **Build it** on one that fits the batch plan; you choose which of the Coordinator's suggestions to send, and add each question to the bank at its review. Nothing reaches the bank without your **Add to bank**, or your explicit request in the chat.

## Next

When it ends, a **Next** bar offers **Download all for Moodle** (the questions in the bank, in one file), **Make a quiz from these** and **Back to issue #N**. The drafts of questions not added wait in [In progress](drafts.md).

## See also

- [Run a batch](../tasks/run-a-batch.md)
- [The assistants](../concepts/assistants.md)
