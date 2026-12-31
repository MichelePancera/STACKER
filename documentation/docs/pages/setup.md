---
description: "The desktop app's first screen: try the example bank, bring in your questions from Moodle, write one, or open a bank you have."
page: setup
---
# Setup

What the desktop app shows the first time it opens, and whenever it has no [bank](../glossary.md#bank): one screen that asks where you want to start. Each choice takes you straight into the app. You need no account and no key.

![The first screen: Try the example bank, Bring in my questions from Moodle, Write a question and Open a bank I already have, beside a picture of a wrong answer getting its reason.](../assets/screens/setup.png)

## What it shows

- **Try the example bank**: makes a bank of thirteen questions, from the samples STACK is shipped with, and opens the first. Answer it as a student would, get it wrong, change it, break it: it is yours.
- **Bring in my questions from Moodle**: choose the Moodle XML file you exported (in Moodle: Question bank, Export, Moodle XML format). The app makes a bank called "My questions", STACK tries every question in the file, and you choose which come in.
- **Write a question**: makes the same bank, "My questions", and opens [New question](new_question.md).
- **Open a bank I already have**: **Copy a bank from GitHub**, which asks you to sign in there once, or **Use a folder on this computer**. They work as in [Settings › Banks](settings.md#banks).

The first three make a bank **on this computer**: a folder of its own, with every version of every question, and its drafts and issues. Nobody else sees it. To share it, or to have it on another computer, **Put on GitHub** in [Settings › Banks](settings.md#banks) takes it there whole. To show and check a question, the app sends it to a [STACK](../glossary.md#stack) server: IDEMS's, unless you choose another in [Settings › STACK](settings.md#stack).

### Where STACK runs

On Windows and on a Mac with an Apple chip, when the app offers it, **Put STACK on this computer** downloads STACK itself (136 MB on Windows, 42 MB on a Mac) while you start working. Checks then take seconds, on every variant, and work without internet. Without it, the app uses IDEMS's server, shared with others: slower, and two variants first. [Settings › STACK](settings.md#stack) changes it any time.

### An AI key

Under the choices, **Add it now** takes a key for one AI provider: **Anthropic (Claude)**, **xAI (Grok)** or **OpenRouter**. Paste it and **Check and save**: the app checks it, then your computer keeps it safely (Windows' Credential Manager, a Mac's Keychain). The page shows which model the Planner, the AI author and the Guide get, and which the Reference picker gets. It can wait: only the AI assistants need a key, and [Settings › AI keys](settings.md#ai-keys) takes one any time (an OpenAI key too).

!!! note "You decide"
    Whether to use the AI assistants at all, and whether a bank ever leaves this computer.

## If something doesn't work

- **"We can't reach GitHub."**: only copying a bank from GitHub needs it. **Try again** when you are connected, or go **Back** and start another way.
- **"The app couldn't start git…"**: git keeps every version of your questions. the app has it on Windows and on a Mac with an Apple chip; on an older Mac, the message says what to type once in Terminal.
- **No internet**: the example bank opens, and its questions show as they first look. Checking an answer waits for the connection.

Outside the desktop app, Setup says it is part of the desktop app and offers **Go to your questions**.

## Next

- [First steps](../start/first-steps.md).
- [New question](new_question.md), for your first question.

## See also

- [Install the app](../start/install.md)
- [Banks and versions](../concepts/banks-and-versions.md)
- [Costs and AI keys](../concepts/costs-and-keys.md)
