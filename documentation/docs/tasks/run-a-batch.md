---
description: "How to run an issue with several questions as a batch: sub-issues, one Planner each, the Coordinator, approving plans, reviewing and adding each question."
---
# Run a batch

A [batch](../glossary.md#batch) runs an issue's questions together: one Planner for each sub-issue, a few at a time, with the Coordinator keeping them in step and checking the final reviews against each other.

```mermaid
flowchart TD
  Issue["Issue: 5 questions on eigenvalues"] --> S1[Sub-issue 1] & S2[Sub-issue 2] & S3[Sub-issue 3]
  S1 --> P1[Planner 1]
  S2 --> P2[Planner 2]
  S3 --> P3[Planner 3]
  C[Coordinator] -. steers and checks .-> P1 & P2 & P3
```

1. **Write the issue and its sub-issues**, one per question, on [Issues](../pages/requests.md) and [the issue's page](../pages/request.md).
2. **Press Run as a batch** on the issue (it shows once the issue has two or more open sub-issues). It only reads the issue; [the batch's page](../pages/batch.md) opens. You can also ask the Guide in the chat to run an issue as a batch: it hands the issue to the Coordinator, which can propose the list of questions.
3. **Agree the list.** Talk to the Coordinator in the chat beside the list: which questions, and which follows which. To work from a document (a chapter, an exercise sheet), add it on [Materials](../pages/materials.md) or drop it in the chat, then name it under **Choose documents** or tell the Coordinator.
4. **Agree the batch plan.** The Coordinator writes it: what every question shares, then a row for each question with its aim and, from a document, its pages. Every Planner reads it. Edit it with **Edit the batch plan** if you like, then press **Approve the batch plan**, on the page or in the chat. The Coordinator is told, and carries on.
5. **Say where new questions go**, a category of the bank, and press **Start with N questions**. Each question gets a sub-issue, a draft and its own Planner.
6. **Approve the plans.** Once every running Planner's plan is ready, the Coordinator checks them against the batch plan and each other, and sends a Planner a change itself where they don't fit. Then tick each plan and press **Approve selected**, or **Approve all plans**. The first approved plan builds alone, then the rest.
7. **Review each question.** **Review Q1** opens its Planner's page with the review, including what the Tricky student and the Typical student found when they tried the draft. Answer the review and press **Add to bank**: STACK checks the question and runs its own tests on every variant the check tries first.
8. **Send the Coordinator's suggestions.** Once every question has its final review, the Coordinator checks them against each other in its chat (**Talk to the Coordinator** opens it). Its suggested changes show on each row: **Send to Q1's Planner** or **Send all suggestions**.
9. **When it ends**, the **Next** bar offers **Download all for Moodle** and **Make a quiz from these**. The issue closes when every question is in the bank.

!!! note "You decide"
    You approve the batch plan and each question's plan, or let the Coordinator press **Build it** on one that fits the batch plan. The Coordinator sends a Planner a change to its plan itself only a few times, and never one you are talking to; untick **The Coordinator checks the plans** to have its changes wait for you. You choose which suggestions to send after the reviews, and add each question at its review. Nothing goes into the bank without your **Add to bank**, or your explicit request in the chat.

You can step in at any time: open a question's conversation and talk to its Planner yourself (**Hand back** returns it to the Coordinator), or edit a draft by hand. If the app restarts, the batch pauses; **Resume** starts each Planner again on its draft.

## See also

- [The assistants](../concepts/assistants.md)
- [Work with colleagues](work-with-colleagues.md)
