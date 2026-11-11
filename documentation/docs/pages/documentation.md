---
description: The Reference pages tab of Assistants lists what the assistants read (cheat-sheets, STACK's documentation, example questions, this documentation) and lets you change, switch off or add a page for yourself.
page: documentation
---
# Reference pages

Reference pages lists the material the assistants read, and lets you keep your own copy of any page, switch one off, or add one. Open it from **Settings** (the gear): **Assistants**, under For experts, then the **Reference pages** tab.

![The list of reference pages by folder on the left, with its search box, and the open page's text on the right with Switch off and Save.](../assets/screens/documentation.png)

## What it shows

- **The folders**, each with how many pages it holds:
    - **Cheat-sheets**: short [reference sheets](../glossary.md#reference-sheet) on STACK. For each question the Reference picker chooses among them, the AI author reads the chosen ones, and the Planner sees their names. This folder is open when you arrive.
    - **STACK documentation**: the app's copy of [STACK's documentation](https://docs.stack-assessment.org/en/Authoring/). The Planner and the AI author can open any page of it; the Guide and the Coordinator, the pages this documentation links to.
    - **Example questions**: whole questions the Planner and the AI author can open.
    - **App documentation**: the pages of this documentation, which the assistants can read too.
- **In the list**, a page you changed is marked **yours**, one you added **added**, and one switched off **off**.
- **The open page**: its path; **The app's**, "Your copy · differs from the default", **Switched off** or **Your page**; who reads it; and its text, which you can edit.

Your copy of a page is kept on this computer, and every assistant reads it instead of the app's from its next step. For **App documentation**, your copy changes what your own assistants read, not this site.

## Buttons

- **Find a page: title or path**: the search box. It finds a page by words in its path or its title, and says so when nothing matches.
- **Add a page**: asks for the **Folder**, a **Name** (a path inside the folder ending in `.md`, or `.xml` for an example question) and the **Text**, then **Add the page**. A cheat-sheet should start with a one-line summary: the Reference picker reads it to decide when the sheet applies.
- **Save**: keeps your copy of the open page.
- **Discard changes**: puts back the text as it was saved.
- **Switch off**: no assistant sees the page. **Switch on** gives it back.
- **Back to default**: deletes your copy, and the assistants read the app's page again.
- **Delete**: on a page you added, removes it.

If a page was changed from the chat while you typed, **Save** refuses rather than overwrite that change unseen.

!!! note "You decide"
    What the assistants read on STACK and on this app: the app's page, your copy, or nothing. The app's pages stay as they are for you to go back to.

You can also ask in the chat: the Guide or the Planner changes your copy of a page when you ask in your own words, and the chat shows the change with **Undo**.

## Next

- [Instructions](agents.md), for what each assistant is told about its job.
- [Rules](rules.md), for one-line instructions the assistants follow.

## See also

- [Change what the assistants do](../tasks/change-what-assistants-do.md)
- [STACK in this app](../concepts/stack.md)
