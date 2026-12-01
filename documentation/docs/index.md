---
description: What STACKER is for, what it automates and what it leaves to you, and where to start reading.
---
# STACKER

STACKER is a question bank management and authoring system, empowered by AI, for [STACK](glossary.md#stack) questions in Moodle, on your own or in a team. It keeps your questions in a [bank](glossary.md#bank) with every version, keeps track of the work people ask for in [issues](glossary.md#issues), and lets AI assistants plan, write and test questions with you.

You can interact with the app just by chatting with the assistants, or manually, with its pages and buttons.

It can host different [pipelines](pages/pipeline.md), and much of it is customisable, even in this early version.

A question of yours goes to the open bank, shared by everyone who uses STACKER, only as a [community question](glossary.md#community-question). You choose that at **Add to bank**, where Private is picked, or later on [the question's page](pages/question.md). In a bank set to **Always community** ([its settings](pages/overview.md)), **Add to bank** shares without asking. A community question's new versions go there too, unless you make it private. Making a question private again doesn't remove a copy already in the open bank.

It doesn't automate everything. It takes over the parts where that makes sense, such as writing STACK's XML, checking it on STACK, trying many answers and keeping versions. It stops where your choices matter: the plan, the mark each answer should get, what goes into the bank. At any moment you can step in, by hand or by telling the assistants in the chat. See [What the app does, and what you decide](concepts/you-decide.md).

```mermaid
flowchart LR
  Ask[An issue or an idea] --> Plan[Plan]
  Plan --> Write[Write it yourself<br/>or with the AI]
  Write --> Test[Check with STACK<br/>and the question tests]
  Test --> Bank[In your bank]
  Bank --> Moodle[Download for Moodle<br/>and import it]
```

## What it gives you

- **A question bank you manage.** Categories, every version kept, drafts kept apart until you add them, and downloads for Moodle of one question, a category or a quiz. See [Banks, drafts and versions](concepts/banks-and-versions.md).
- **Teamwork.** Colleagues share a bank. Issues say what is wanted and who is on it, and drafts show who is working on each. See [Work with colleagues](tasks/work-with-colleagues.md).
- **Plans before questions.** Each question written with the AI starts from a plan you agree: what it asks, what varies, how each answer is marked, what students are told.
- **Marking that is tested.** Each build tries the model answer in several forms and the mistakes the [potential response tree](glossary.md#potential-response-tree) looks for, and keeps what it finds as question tests. The review asks you to confirm every mark that differs from the plan, two pretend students try every draft that passes STACK, and **Add to bank** runs the tests on every variant the check tries before the question goes in.

## Where to start

- **New here?** [Install the app](start/install.md), then follow [First steps](start/first-steps.md).
- **Wondering what a page or a button does?** Each page of the app has its own page here, under [Using the app](pages/index.md). In the app, **?** at the top right opens [About STACKER](pages/index.md#about-stacker), whose **Documentation** link opens the help for the page you are on.
- **Want to do one thing?** See [How to](tasks/write-with-ai.md): write a question with the AI or by hand, change one, get questions into Moodle, make a quiz, work with colleagues.
- **Met a word you don't know?** See the [Glossary](glossary.md).

## What it costs

Only messages to the AI cost money, on your own AI key. Writing and checking by hand, the student preview and downloads for Moodle are free and work without a key. See [Costs and keys](concepts/costs-and-keys.md).

## Asking the assistants

The assistants in the chat can read these pages too. Ask them "what does this button do?" or "how do I get this question into Moodle?" from any page.
