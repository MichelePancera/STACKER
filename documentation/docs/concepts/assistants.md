---
description: The AI assistants, what each one does, and how a question passes from one to the next.
---
# The assistants

The app's AI work is split between assistants, each with one job. You talk with three of them in the chat: the Guide, the Planner and the Coordinator. The others work behind them.

```mermaid
flowchart LR
  You((You)) <--> Guide
  Guide -- one question --> Planner
  Guide -- an issue with several questions --> Coordinator
  Coordinator -- one Planner per question --> Planner
  Planner -- the approved plan --> Picker[Reference picker]
  Picker -- reference sheets --> Author[AI author]
  Author <-- every attempt --> STACK[(STACK)]
  Author -- a draft that passes STACK --> Students[Tricky student<br/>Typical student]
  Students -- findings --> Planner
  Author -- the build --> Planner
  Planner -- the decision --> Guide
```

| Assistant | What it does |
|---|---|
| **Guide** | Does what you ask in the chat: finds, checks and shows questions, writes or changes one [at once](#ask-the-guide), or up to 8 new ones together, files [issues](../glossary.md#issues). It hands a question to plan to the Planner, and a set to plan to the Coordinator. |
| **Coordinator** | Runs an issue with several questions as a [batch](../glossary.md#batch): one Planner for each. |
| **Planner** | Plans a question with you, has it built, and reviews every draft with you. |
| **Reference picker** | Chooses the [reference sheets](../glossary.md#reference-sheet) of STACK documentation the AI author reads. |
| **AI author** | Writes the draft from the plan. STACK checks every attempt. |
| **Tricky student** | Tries each draft that passes STACK as a student would, looking for answers it marks wrongly. |
| **Typical student** | Makes the usual mistakes on each draft that passes STACK, and judges the feedback. |

## Ask the Guide

The shortest way to a question is to ask for it in the chat, in your own words and your own language: "a question on simplifying an algebraic fraction, for 15-year-olds", or, with a question open, "smaller numbers", "round brackets", "add a hint for a wrong sign".

- **It writes or changes the question at once**, usually in one to four minutes: the AI author writes it, STACK checks it and runs its question tests, and it opens on your screen as a [draft](../glossary.md#draft).
- **It can tell you how a question behaves**: "does this one work?", "what mark does (x+1)^2 get?". It asks STACK, for free.
- **It checks many at once**: "which questions of algebra don't work?". It lists the ones with something wrong.
- **It takes a Moodle file**: attach the XML and say "does this work?" or "put these in my bank".
- **It changes your bank's settings and description**, such as the feedback every question gives.
- **You see it happen.** A card, **Lightning · no plan**, shows the question's text as it is written, each attempt, what STACK says of it and the author's thinking. It folds when the question is ready; **Show the work** opens it again. After a change, **What changed** opens the old and new lines.
- **The text and its values come first.** A few seconds in, STACK shows the question's text with one set of values, while the answer boxes, the marking and the tests are still being written. It is so on every road.
- **It looks in the banks first**: your own, the open bank and the community banks. When a question there is close to yours, the author may start from it, and the card names what was found.
- **Not the road you wanted?** On that card, **Stop, and plan it first** opens New question with your words, to agree a plan before anything is written. When the question is ready, **Edit by hand** opens it in [the editor](../pages/editor.md).
- **A small change stays small**: "smaller numbers" changes the numbers and nothing else.
- **"Throw the draft away"** deletes it; the bank keeps its version.
- **"Bigger text", "dark"** change how the app looks for you.
- **"Put it back"** undoes its last change, or goes back to an earlier version.
- **"Give me algebra for Moodle"** puts a **Download for Moodle** button in the chat, for a question, several, a draft, a category or the whole bank, always in one file.
- **"I need these on paper"** puts a **Print** button in the chat: a sheet to print or save as a PDF, with the answers on a page of their own if you want them. Questions still in draft can be on it too.
- **"Is the bank any good? I need a report"** gives you one, with a **Copy** button that keeps its tables for an email or a document.
- **"Add it"** puts the draft in your bank, after the same check as **Add to bank**.
- **It can go online**: read a page you name, or search the web. It asks you the first time ([Settings › Internet](../pages/settings.md#internet)); so do the Planner and the Coordinator.

A new question made this way is on your screen before the practice students have tried it. They try it then, in about a minute, while you look, and one line in the chat says what they found. Doubts about the marking are listed; smaller remarks, about the feedback or the display, are folded. Tick the ones you agree with and click **Put right what is ticked**: nobody has checked them, and they can be wrong. A question you only changed is not tried again. For a plan first and a review, use **+ New question**, then **Make the question**: that is the road below.

## A question's road

1. You ask, in the chat or with **Write it with the AI**.
2. The Planner agrees a [plan](../glossary.md#plan) with you: what the question asks, what varies, how it is marked.
3. **Build it**: the AI author writes the question, and STACK checks each attempt.
4. The two students try the draft. The Planner goes through the result with you, one plain question at a time ("Should this answer get full marks?").
5. You decide: **Add to bank**, **Fix these and build again** (what you marked goes back to be fixed), **Ask for changes**, or **Keep as a draft**.

Nothing goes into your bank unless you press **Add to bank**, or ask for it in the chat; either way, STACK checks it and runs its own tests first.

## Two pipelines

A pipeline is a way of planning and building a question: which assistants run, and the code between them. There are three, and the [Assistants](../pages/pipeline.md) page shows each:

- **Ours**, the default: everything above.
- **Small steps**: the same road, cut into small steps each checked by code, so that each step can run on a small model. Small steps' Planner (four small assistants: the plan drafter, router, listener and voice) plans with you one question at a time; the Maxima author, the text author, the blind solver and the diagnostician build; the Variants designer can say first which draws make a fair exercise. With the variants-as-a-list tool on, the Variants chooser decides how the variants are made (drawn in Maxima, or a list) and the Variants writer writes the list, by hand or in Python, with the conditions every variant meets; code leaves out the ones that fail and says which. The review stays the Planner's. A change to a question already in your bank goes to ours.
- **Ben system (demonstration)**: Ben Davies's toolkit inside STACKER. His planner, author, reviewer and enricher, with his own instructions and checks; STACKER's review, students and bank around them. No Moodle.

**Use this one** on the Assistants page chooses the pipeline your next questions use.

## Changing what they do

- On the [Assistants](../pages/pipeline.md) page, each assistant's box sets its model and effort, and switches it off where that is possible. With the AI author off, you write by hand and a build only checks your draft with STACK. With a student off, the review goes ahead without its findings.
- [Rules](../pages/rules.md) are standing instructions: yours reach the Guide, the Planner, the AI author and the Coordinator; a bank's rules reach all of them but the Guide.
- [Instructions](../pages/agents.md) show what each assistant is told. You can keep your own copy of any part.

See [Change what the assistants do](../tasks/change-what-assistants-do.md).

## Asking them about the app

The Guide, the Planner and the Coordinator can read this documentation. Ask them how something in the app works; they answer from these pages and can open the page they are talking about.
