---
description: "Issues, the bank's GitHub issues: the work you and colleagues ask for, its sub-issues, who is on each, and the one button that starts it."
page: requests
---
# Issues

**Issues** lists the bank's [issues](../glossary.md#issues) on GitHub: what you or a colleague asked for ("We need 5 questions on eigenvalues"), who is working on each, and how far it has got. Open it with **Issues** in the top bar.

![Issues: the open issues with their sub-issues indented under them, who is working on each with Assign, and each row's start button.](../assets/screens/requests.png)

## What it shows

- **The head**: "Issues", the bank, when the list was read from GitHub ("read 3 min ago") with a ⟳ button that reads it again now, and **New issue**. The list read last time shows at once, even after the app was closed, and is read again in the background; if GitHub can't be reached, the head says so and the older list stays.
- **Open** · **Closed**: which issues the list shows. Closed ones are marked **Done** or **Not planned**.
- **The list**, yours first (assigned to you, or with a draft you are on). Sub-issues sit indented under their parent. For each issue:
  - its title, which opens [the issue's page](request.md);
  - **#N on GitHub ↗**, who opened it and when, the parent it is part of, how many of its sub-issues are done, and how many drafts were made for it;
  - **Who is working on it**: the people assigned on GitHub, or "Nobody yet", with **Assign**;
  - its start button (see Buttons).

"Working on it" is GitHub's assignee: a flag colleagues can see, never a lock.

## Buttons

- **New issue**: writes an issue on the bank's GitHub. Fill in **What's needed, in a line**, **Details** (optional) and **For whom** (optional; "Anyone: whoever picks it up"), then **Create the issue**. Nobody is assigned unless you choose someone.
- **Assign**: a menu of the people GitHub lets you assign in this bank. Tick or untick a name; it applies to the issue and its drafts.
- Each row offers one start, in this order:
  - **Open the batch**: a batch is running for this issue.
  - **Open the issue**: the issue is yours and already has a draft.
  - **Run as a batch**: the issue has two or more open sub-issues. It only reads the issue from GitHub and opens [the batch's page](batch.md); nothing is created until you start it there.
  - **Start working on this**: opens the dialog that makes a draft for the issue, by hand or with the AI. See [the issue's page](request.md#start-working-on-this).
- **⋯** (More for the issue), at the end of each row, without opening the issue:
  - **Close: done** or **Close: not planned**: closes it at once (it can be reopened from its page). The row stays, greyed, with "Closing…", until GitHub has closed it, then moves to **Closed**.
  - **Delete…**: deletes the issue on GitHub for everyone, with its comments; it can't be brought back. It asks you once, then the row stays, greyed, with "Deleting…", until it is gone. GitHub lets only the bank's admins delete an issue; for anyone else the page says so and suggests **Close: not planned**. It is refused while work hangs on the issue: a batch running for it, drafts made for it (discard them in [In progress](drafts.md) first), or sub-issues still open.

If a close or a delete fails, the row comes back to normal and the page says why.

!!! note "You decide"
    You write what an issue asks for and who it is for. Assigning someone is a visible flag on GitHub, not a lock: anyone can still open and finish the work.

## Next

From here you usually open an issue, start working on one, or run one with sub-issues as a batch. You can also ask the Guide in the chat to find an issue or file one for you.

## See also

- [Work with colleagues](../tasks/work-with-colleagues.md)
- [Run a batch](../tasks/run-a-batch.md)
- [In progress](drafts.md)
