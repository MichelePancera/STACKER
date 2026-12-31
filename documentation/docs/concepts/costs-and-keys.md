---
description: What costs money in the app (only messages to the AI, on your own key), which AI keys it takes, the models and thinking effort each assistant uses, and prompt caching.
---
# Costs and AI keys

Only the messages to the AI cost money, and they are billed by your AI provider to your own key. Everything else in the app is free and works without a key.

## What costs money

- **Each message an assistant sends to the AI**: the Guide answering in the chat, the Planner planning and reviewing, the AI author writing, the students trying a draft, and the rest.
- **An image** you attach to a chat message or add to [Your materials](../glossary.md#your-materials): the AI turns it into text once.

Free, with or without a key: writing and editing by hand, [Check with STACK](../glossary.md#check-with-stack), the student preview, [Add to bank](../glossary.md#add-to-bank), downloading for Moodle, and everything on GitHub. The app sets no spending limit of its own.

## AI keys

[Settings › AI keys](../pages/settings.md#ai-keys) takes an **Anthropic (Claude)**, an **xAI (Grok)**, an **OpenAI (GPT)** or an **OpenRouter** key, or several. OpenRouter is one key for many providers' models, open ones among them. The app checks a key with a free request, then your computer keeps it safely; it is never shown again. One key is enough: every assistant then runs on that provider. Colleagues on the same bank don't share keys: each person's assistants run on their own.

## Models and thinking effort

Each assistant has a model and a thinking effort: how much the model works an answer out before giving it. More effort usually means a slower answer and more to pay. The recommended setup:

| Assistant | With an Anthropic key | With only an xAI key |
|---|---|---|
| Guide | Claude Sonnet 5.6, low | Grok 4.6, low |
| Coordinator | Claude Sonnet 5.6, low | Grok 4.6, low |
| Planner | Claude Sonnet 5.6, medium | Grok 4.6, medium |
| Reference picker | Claude Haiku 5.5, low | Grok 4.20 (fast, no reasoning), no effort setting |
| AI author | Claude Sonnet 5.6, low | Grok 4.6, low |
| Tricky student | Claude Sonnet 5.6, medium | Grok 4.6, medium |
| Typical student | Claude Sonnet 5.6, medium | Grok 4.6, medium |

With only an OpenAI key, every assistant runs on GPT-6.2 Sol (the Reference picker at low effort). With only an OpenRouter key, the assistants run on GPT-6.2 Sol through OpenRouter, and the Reference picker on GLM-5.3 Flash, an open model.

With several keys, the recommended setup is that of the first one of Anthropic, xAI, OpenAI and OpenRouter you have. You change any assistant's model and effort in its box on the [Assistants page](../pages/pipeline.md), where you can also switch off the AI author, the two students and the Coordinator.

To change the model of **all** of them at once, press **Change** where a question is started, on [the Overview](../pages/overview.md) or [New question](../pages/new_question.md). It says about what one question costs with Quick and with Careful, on each of three choices:

- **Recommended**: each assistant on the model that does its job well, as in the table.
- **Cheapest**: with an Anthropic key, Claude Haiku 5.5.
- **Strongest**: the best model your key gives.

The figures come from the questions made while the app was tested, so yours will cost a little more or less. **All the models** lists every one your keys can use, with its price for a million tokens, read / written; a page of text is roughly 500 tokens. Models a newer one replaces are together at the end, as **Earlier models**.

Once a day, while the app is open, it reads the providers' own lists of models: a model a provider no longer offers leaves the list, and a price that changed is changed here too. It is free and sends nothing of yours: OpenRouter's public list is asked without a key, and a provider's own list with the key you gave for it. When OpenRouter says what an answer cost, that is the figure the app shows.

!!! warning "Not all of them have been tried"
    STACKER is measured with Claude Sonnet and Claude Haiku. The others are there for you to try: look at a few questions before you make many.

!!! note "You decide"
    Which provider, which model and how much effort each assistant gets, and so what the AI costs you. The Assistants page shows "Your choice" on a box you changed, with **Back to default**.

## Prompt caching

With Claude models, the provider can keep the long start of an assistant's messages, which repeats every time, so the messages after it cost less. On the Assistants page, **For all assistants** › **Prompt caching (Anthropic models only)** keeps it for **5 minutes** or **1 hour**, the default. Keeping it for an hour costs a little more each time it is kept, but it lasts through longer pauses in a conversation. Grok's and OpenAI's models keep it by themselves, with nothing to set.
