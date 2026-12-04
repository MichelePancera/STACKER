---
description: Setup, the desktop app's first run, takes you through GitHub, your banks and an optional AI key, then shows About STACKER and your first question.
page: setup
---
# Setup

Setup is what the desktop app shows the first time it opens: four steps, **GitHub**, **Your banks**, **AI (optional)** and **Ready**, marked along the top. Until you leave the Ready step with one of its buttons, opening the app brings you back here.

![The Setup steps along the top, on the AI step: Without AI for now, Anthropic (Claude), xAI (Grok) and OpenRouter as four choices, Anthropic chosen and its key checked.](../assets/screens/setup.png)

## What it shows

### GitHub

Your questions live in your own [banks](../glossary.md#bank) on GitHub, and the app uses your GitHub account to save and share them. If this computer is already signed in, it says so with your GitHub name. If not, **Sign in with GitHub** gives you a code to type on GitHub's page; there is also a link to create a free GitHub account.

### Your banks

Add at least one bank, in one of three ways: **Use a bank already on this computer**, **Copy a bank from GitHub**, or **Start a new bank**. They work as in [Settings › Banks](settings.md#banks). The banks you added are listed with a tick.

### AI (optional)

Choose **Without AI for now**, **Anthropic (Claude)**, **xAI (Grok)** or **OpenRouter**. An OpenAI key is added later, in [Settings › AI keys](settings.md#ai-keys). With a provider, paste its key and **Check and save**: the app checks it, then your computer keeps it safely (Windows' Credential Manager, a Mac's Keychain). The step then shows which model the Planner, the AI author and the Guide get, and which the Reference picker gets. Everything except the AI assistants works without a key.

### Ready

"You're set up.", then [About STACKER](index.md#about-stacker) (the same as **?** in the top bar), the way to your first question, and **What you set up**: your GitHub name, your banks, your AI key, the open bank, the STACK server that checks your questions, and the folder of your settings and logs.

The **open bank** is a shared bank of STACK questions with their plans. The Planner looks in it, and in your own banks, for questions like the one you ask for, and the AI author can use its questions as examples. The app copies it to this computer by itself, from the repository `IDEMSInternational/STACKER-open-bank`, and updates it once a day; you can change where it copies it from in [Settings › Banks](settings.md#open-bank). **Open bank** says one of:

- "Copying it to this computer…" or "Updating it…", while the app does it. It carries on by itself.
- "found", with its folder and when it was last updated. If the last update didn't work, the reason is under it: the copy you have is still used.
- "not found", with what is missing and how to fix it. The open bank is public on GitHub, so it needs no login: the usual reason is no internet connection, or an address changed in Settings.

Without it, the assistants still work, from your own banks and from scratch.

## Buttons

- **Continue as @<your name>**, or **Continue without signing in**: the next step. Without GitHub, saving and sharing wait until you sign in in [Settings › GitHub](settings.md#github).
- **Continue**, on Your banks: off until you have added a bank.
- **Continue without AI**, or **Continue** once the key is checked and saved.
- **Back**: the step before.
- On Ready:
    - **Write it with the AI**: filled when you saved a key and chose a provider. It opens New question on the AI's road. Without AI, it isn't offered.
    - **Write it myself**: filled when you chose no AI. It opens New question on the hand road.
    - **Look around first**: opens your questions.
    - **Try again**, beside an open bank not found: copies it again at once.
    - **Update now**, beside an open bank found: updates it at once rather than wait for the day's update.

!!! note "You decide"
    Whether to use the AI assistants at all. Without a key you write, check and add questions by hand; you can add a key later in [Settings › AI keys](settings.md#ai-keys).

Outside the desktop app, Setup says it is part of the desktop app and offers **Go to your questions**.

## Next

- [New question](new_question.md), for your first question.
- [First steps](../start/first-steps.md).

## See also

- [Install the app](../start/install.md)
- [Costs and AI keys](../concepts/costs-and-keys.md)
