---
description: The Rules tab of Assistants holds your standing instructions (My rules, in every bank or one) and the bank's shared rules, and the order that decides which wins.
page: rules
---
# Rules

Rules holds the one-line instructions the assistants follow on top of their own [instructions](../glossary.md#instructions): yours, and the ones shared by everyone on a [bank](../glossary.md#bank). Open it from **Settings** (the gear): **Assistants**, under For experts, then the **Rules** tab; it opens in the last bank you used.

![The Which wins list of layers at the top, then the My rules tab with its text box and Save.](../assets/screens/rules.png)

## What it shows

- **Which wins**: the layers of [rules](../glossary.md#rules) in the order the assistants read them. Where two disagree, the lower one wins, and the assistant tells you the first time that happens in a conversation.
    - First, always: "The assistants' own instructions" (on [Instructions](agents.md)).
    - Then, in your order: **This bank's rules**, **My rules, in every bank**, **My rules for this bank**.
    - Last, always: "This issue: its plan", edited on the issue's page and the plan.
- **My rules**: yours only, kept on this computer, one rule per line. **Where they apply** chooses **In every bank** (the Guide, the Planner, the AI author and the Coordinator follow them) or **In <bank> only** (the Planner, the AI author and the Coordinator follow them in that bank).
- **This bank's rules**: a file in the bank on GitHub, shared with everyone working on it. The Planner, the AI author and the Coordinator follow them in this bank. A change is proposed first, and applies once someone who can change the bank accepts it; until then the assistants follow the rules in use.
- **Your proposal**, when you have one open: marked **Waiting for review**, with a link to it on GitHub and, folded, the rules **In use now**.

## Buttons

- **Up** / **Down**, or dragging a layer: changes the order in **Which wins**. It saves at once, and the next message follows it.
- **My rules** / **This bank's rules**: the two tabs.
- **Save**, on My rules: keeps your rules at once.
- **Save for everyone**, on This bank's rules: puts your text in use for everyone on the bank at once, if you can change the bank on GitHub. If the bank asks for somebody else's yes, it stays a proposal and the page says so.
- **Propose the change**, on This bank's rules: opens a [pull request](../glossary.md#pull-request) on GitHub with your text. With a proposal already open the button says **Update the proposal**.
- **Accept the change**: puts your proposal into the bank, and everyone on the bank follows it from then on. It works for someone who can change the bank on GitHub.
- **Withdraw**: closes your proposal; the rules in use stay as they are.
- **Discard changes**: puts back the text as it was saved.

Ctrl+S saves the tab on screen. Leaving the page with changes not saved asks you first.

!!! note "You decide"
    What the assistants follow beyond their own instructions, and which layer wins. Your own rules need only **Save**. A change to the bank's rules reaches your colleagues with **Save for everyone**, or, when somebody should read it first, with **Propose the change** and then **Accept the change**.

You can also ask in the chat, "remember to write the solution in Italian" for example: the Guide or the Planner saves the rule, and the chat shows it with **Undo**. An assistant may also save to My rules a rule it noticed, and the chat says so. A bank's rules change only when you ask for it in your own words.

## Next

- [Instructions](agents.md), to change a part of what one assistant is told.
- [The Assistants page](pipeline.md).

## See also

- [Change what the assistants do](../tasks/change-what-assistants-do.md)
- [Work with colleagues](../tasks/work-with-colleagues.md)
