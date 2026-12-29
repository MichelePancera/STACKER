---
description: "How to run an issue with several questions as a batch: sub-issues, one Planner each, the Coordinator, approving plans, reviewing and adding each question."
---
# Run a batch

!!! tip "Just want several questions?"
    [Questions together](../pages/set.md) is the short way: on **+ New question**, **Several together**, with **Lightning** or **Deep**, or by asking in the chat ("four questions on derivatives, getting harder"). They are written side by side on one page, changed there, and added with one click. A batch, below, is for a set shared out as issues, with a plan and a Planner for each question.

A [batch](../glossary.md#batch) runs an issue's questions together: one Planner for each sub-issue, a few at a time, with the Coordinator keeping them in step and checking the final reviews against each other.

```mermaid
flowchart TD
  Issue["Issue: 5 questions on eigenvalues"] --> S1[Sub-issue 1] & S2[Sub-issue 2] & S3[Sub-issue 3]
  S1 --> P1[Planner 1]
  S2 --> P2[Planner 2]
  S3 --> P3[Planner 3]
  C[Coordinator] -. steers and checks .-> P1 & P2 & P3
```

1. **Start from an issue**, with a sub-issue for each question if you have them: press **Run as a batch** on it, on [Issues](../pages/requests.md) or [its page](../pages/request.md). You can also ask the Guide in the chat.
2. **Or say what you want.** Press **+ New question**, pick **Several together**, describe the set (or attach an exercise sheet), pick **Small steps** or a pipeline of your own, and press **Make the questions**. It makes an issue for the set in your bank, and [the batch's page](../pages/batch.md) opens with the Coordinator proposing the list.
3. **Agree the list.** Talk to the Coordinator in the chat beside the list: which questions, and which follows which. To work from a document (a chapter, an exercise sheet), add it on [Materials](../pages/materials.md) or drop it in the chat, then name it under **Choose documents** or tell the Coordinator.
4. **Agree the batch plan**, if you want one. The Coordinator writes it when you ask: what every question shares, then a row for each question with its aim and, from a document, its pages. Every Planner reads it. You can change it with **Edit the batch plan**.
5. **Start.** Choose whether to **Make them all, and show me the finished questions** or **Show me each plan first**, say where new questions go, a category of the bank, and press **Start with N questions** (**Approve this and start with N questions** when there is a batch plan). Each question gets a sub-issue, a draft and its own Planner. You can leave the page.
6. **Answer what they ask.** A Planner that needs something asks on its row: answer there, press **You decide**, or **Let them all decide**. If you chose to see each plan, press **Build it** on each, or **Build all plans**. The first plan builds alone, then the rest.
7. **Review and add.** Try the finished questions. **Add all that passed** puts in every one with nothing left to decide. For the others, **Review Q1** opens its Planner's page with the review, including what the Tricky student and the Typical student found when they tried the draft. Answer the review and press **Add to bank**: STACK checks the question and runs its own tests on every variant the check tries first.
8. **Send the Coordinator's suggestions.** Once every question has its final review, the Coordinator checks them against each other in its chat (**Talk to the Coordinator** opens it). Its suggested changes show on each row: **Send to Q1's Planner** or **Send all suggestions**.
9. **When it ends**, the **Next** bar offers **Download all for Moodle** and **Make a quiz from these**. The issue closes when every question is in the bank.

!!! note "You decide"
    You choose whether each plan waits for you. The Coordinator sends a Planner a change to its plan itself only a few times, and never one you are talking to; untick **The Coordinator checks the plans** to have its changes wait for you. You choose which suggestions to send after the reviews, and add the questions, one by one or all that passed. Nothing goes into the bank without your **Add to bank** or **Add all that passed**, or your explicit request in the chat.

You can step in at any time: open a question's conversation and talk to its Planner yourself (**Hand back** returns it to the Coordinator), or edit a draft by hand. If the app restarts, the batch pauses; **Resume** starts each unfinished question again on its draft, and keeps the finished ones as drafts to add.

## See also

- [The assistants](../concepts/assistants.md)
- [Work with colleagues](work-with-colleagues.md)
