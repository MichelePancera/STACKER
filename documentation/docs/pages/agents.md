---
description: The Instructions tab of Assistants shows what each assistant is told, part by part, and lets you keep your own copy of any part.
page: agents
---
# Instructions

Instructions shows what each [assistant](../glossary.md#assistants) is told before it works, its [instructions](../glossary.md#instructions), part by part, and lets you keep your own copy of any part. Open it from **Settings** (the gear): **Assistants**, under For experts, then the **Instructions** tab, or with an assistant's name on the [Assistants page](pipeline.md).

![The table of assistants above one assistant's instructions: its parts listed on the left, the open part's text on the right with Save.](../assets/screens/agents.png)

## What it shows

- **The table of assistants**: each one's name and job, and how many of its parts are yours. In the desktop app the table also shows whether each one is on, its model and its thinking effort. You change those on the [Assistants page](pipeline.md), not here.
- **"<Name>'s instructions"**: the open assistant's parts on the left, in the order it reads them, some in a group (the AI author's **STACK** parts, for example). A part marked **yours** is your own copy, **off** means it is blank, and a dot means changes not saved yet.
- **The open part**:
    - its name, marked **The app's**, or "Your copy · differs from the default" when you changed it;
    - a line saying whose text the assistant reads;
    - the text itself, which you can edit;
    - under it, a line for each placeholder in the part, such as `{bank_list}`: keep it, because the app fills it in;
    - which file the part is.

Your copy is kept on this computer and the assistant reads it instead of the app's, in every bank. A part left blank is switched off: the assistant doesn't get it. Your [rules](../glossary.md#rules) and each [bank](../glossary.md#bank)'s rules come after these instructions: see [Rules](rules.md).

## Buttons

- **Edit**, in an assistant's row: opens its parts below. The row already open says **Open below**.
- **Save**: keeps your copy of the part, and the assistant reads it from then on. Ctrl+S does the same. If the part was changed from the chat while you typed, Save refuses rather than overwrite that change unseen.
- **Discard changes**: puts back the text as it was saved.
- **Back to default**: asks first, then deletes your copy, and the assistant reads the app's text again. Download your copy first if you may want it back.
- **Download**: the text on screen, as a file.
- **Upload…**: a `.md` or `.txt` file replaces the text on screen. Nothing is kept until you **Save**.

Leaving the page with changes not saved asks you first.

!!! note "You decide"
    Whether an assistant reads the app's text or your copy of a part. Your copy applies only to you; **Back to default** returns to the app's text at any time.

You can also ask in the chat: the Guide or the Planner changes your copy of a part when you ask in your own words, and the chat shows the change with **Undo**.

## Next

- [The Assistants page](pipeline.md), to switch an assistant or change its model.
- [Reference pages](documentation.md), for what the assistants read on STACK.
- [Rules](rules.md), for one-line instructions the assistants follow on top of these.

## See also

- [Change what the assistants do](../tasks/change-what-assistants-do.md)
- [The assistants](../concepts/assistants.md)
