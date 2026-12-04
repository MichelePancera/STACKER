---
description: "In progress, the bank's unfinished work for the whole team: what waits for you, the batches still running, and every draft not in the bank yet, with who is working on it and its next step."
page: drafts
---
# In progress

**In progress** lists everything that isn't in your bank yet, yours and your colleagues'. Open it with **In progress** in the top bar, beside **Issues**.

![In progress: Waiting for you on top, then the drafts table with who is working on each draft and its own steps, such as See it and Add to bank.](../assets/screens/drafts.png)

## What it shows

- **The head**: the bank's name, and when the drafts were read from GitHub ("read 3 min ago") with a ⟳ button that reads them again now. The list read last time shows at once, even after the app was closed, and is read again in the background; if GitHub can't be reached, the head says so and the older list stays. When nothing waits for you, a line says so, with **New question**.
- **Waiting for you**: one card for each thing that needs you. That can be the question this tab's chat is writing with the AI, when its plan or review is ready, a batch with plans to approve or questions to review, a paused batch or one ready to start, a [draft](../glossary.md#draft) of yours, an issue assigned to you with no draft yet, or a [quiz](../glossary.md#quiz) draft of yours. Each card has its one step: **Open it**, **Open the batch**, **See it**, **Carry on with the AI**, **Start working on this** or **Finish it**. The first card's button is the page's filled button. The number beside **In progress** in the top bar counts these, except the question this tab's chat is on, which the top bar shows already.
- **With the AI author, in this chat**: the question this browser tab's chat is writing with the AI, while that work is open, with **Open it**.
- **Batches**: each [batch](../glossary.md#batch) still being agreed or running, with its issue, how many questions it has and where it stands.
- **Drafts**, yours first. For each draft:
  - **Draft**: the question or quiz it holds, marked "new question" when the bank doesn't have it yet. A batch's draft says which batch it is in. **On GitHub ↗** opens its [pull request](../glossary.md#pull-request).
  - **For**: the issue it answers, or "No issue".
  - **Who is working on it**: the people on it, and where the draft stands, for example "Ready for review", "Didn't pass STACK's checks" or "anna's assistant is writing it".
  - **Last saved**, and the draft's own steps (see Buttons).

Colleagues, downloads for Moodle and everything else that uses the bank keep getting the bank's own version until a draft is added.

## Buttons

- **See it**: opens the question's page, showing the draft.
- **Add to bank**: makes the draft the bank's current [version](../glossary.md#version). STACK checks it first and runs the question's own tests on every variant the check tries. If a test fails, nothing is added: the row lists the failing tests, with **Add anyway**. If adding closes an issue or someone else is on the draft, it asks you once more first. Each time, it also asks whether the question is a [Community question](../glossary.md#community-question) (it goes to the open bank too, with its description, so everyone's search can find it) or a [Private question](../glossary.md#private-question) (it stays in your bank), with **Private question** picked (**Community question** for a question that is one already), until the bank has a default for it ([Overview › Settings](overview.md)).
- **Carry on with the AI**: for a draft that holds only its plan. The Planner starts again from that plan.
- **Open the quiz** and **Add to bank**: for a quiz draft.
- **Open the batch**: for a draft that belongs to a batch. Its question carries on from the batch's page.
- **See it in Rules**: for a draft of the bank's rules.
- **I'm working on it** / **Stop working on it**: puts you on the draft, or takes you off it, so colleagues can see who is on it. It is a flag, not a lock.
- **⋯ › Discard…** (More for the draft, at the end of its row): throws the draft away. Its [pull request](../glossary.md#pull-request) is closed without being added and its branch is deleted; your bank isn't changed. It asks you once (and says who else is on the draft). Then the dialog closes at once and the row stays, greyed, with "Discarding…", until it is gone. It is refused while an assistant is working on the draft, here or on a colleague's computer. A batch's draft has no **Discard…**: abandon it from [the batch's page](batch.md).

A draft whose card is already under Waiting for you says "Waiting for you, above" instead of repeating that card's step.

!!! note "You decide"
    Nothing goes into the bank until someone presses **Add to bank**, or asks the Guide for it in the chat; either way, STACK checks it and runs its own tests first. **Add anyway** is your call: the question goes in even though its own tests fail.

## Next

After **Add to bank**, a **Next** bar says what is now in your bank and offers **Download for Moodle**, and **Open it in your bank** (or **Open the quiz**). At any point you can change a draft by hand from its question's page, or ask in the chat.

A draft changed by hand, whose question has a description? Under the Next bar, one small AI call checks whether the description (its [plan](../glossary.md#plan), once it is in the bank) still fits your changes ("Checking whether its description still fits your changes…"). If a few words should change, it shows them, now and after, with **Apply** and **Leave it**. Nothing changes unless you press **Apply**, which is one change to your bank, made as you. Otherwise it says "Its description still fits your changes." With no AI key set up, it says the description wasn't checked. It runs only here, when the question goes in, never on **Save draft**.

## See also

- [Work with colleagues](../tasks/work-with-colleagues.md)
- [Banks, drafts and versions](../concepts/banks-and-versions.md)
- [Issues](requests.md)
