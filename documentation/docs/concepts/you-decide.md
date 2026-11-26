---
description: What the app automates and what stays your decision, step by step, and how you can step in at any moment, by hand or in the chat.
---
# What the app does, and what you decide

The app doesn't do everything for you. It takes over the slow, repetitive parts: writing STACK's XML, checking it on STACK, trying answers as students would, keeping every version, keeping track of the work. It stops wherever your judgment matters. At every step you can do it by hand instead, or tell the assistants in the chat what you want.

## Step by step

| Step | What the app does | What you decide |
|---|---|---|
| **Asking for work** | The Guide writes an [issue](../glossary.md#issues) and its drafts, but only once you ask. | What the work is, and who is [assigned](../pages/request.md) to it. |
| **The plan** | The Planner drafts a [plan](../glossary.md#plan): the goal, what varies, how each answer is marked, what students are told. | Whether the plan is right. Change it in the chat or by hand on the [plan](../pages/plan.md) page. Nothing is built until you press **Build it**, tell the Planner to go ahead, or, in a batch, the Coordinator presses it for a plan that fits the batch plan. |
| **The build** | The AI author writes the question, and STACK checks every attempt. Before STACK even sees it, the app also checks that every answer box is marked, that there are question tests, that each test in the marking says what it is for, and that no route takes marks away without feedback, unless the plan allows it. | Whether to let it run. **Stop** in the top bar halts it at any moment, and what was done stays. |
| **The tests** | The build tries the model answer in several forms and the mistakes the [marking](../glossary.md#potential-response-tree) looks for, on several [variants](../glossary.md#variant). What marks the same on every variant it tries becomes a [question test](../glossary.md#question-tests). The Planner is told which routes of the marking no test reaches. | Each mark that differs from what the plan said, one plain question at a time: "Should this answer get full marks?" Your answer becomes the test, or the mistake to fix. |
| **The students** | The Tricky student and the Typical student try every draft that passes STACK, without seeing how it is built, and report what looks wrong. | What to change. Their findings go to the Planner, who goes through them with you. |
| **Into the bank** | **Add to bank** runs the question's own tests on every variant the check tries first, and lists any that fail. Asked in the chat, the Guide runs the same check before it merges a draft. | **Add to bank**, **Ask for changes** or **Keep as a draft**. **Add anyway**, when a test fails, is yours alone. |
| **Into Moodle** | **Download for Moodle** makes a file Moodle can import, and links to your own import page. | When and where to import it. The app never connects to Moodle. |

```mermaid
flowchart LR
  Ask --> Plan --> Build --> Review --> Bank[In your bank] --> Moodle
  Y1{{You agree the plan}} -.-> Plan
  Y2{{You confirm each mark}} -.-> Review
  Y3{{You press Add to bank}} -.-> Bank
```

## Personally and in a team

- **Your bank, managed.** Every version is kept, questions sit in categories, and you can move, delete or download any of them. See [Banks, drafts and versions](banks-and-versions.md).
- **Work everyone can see.** Issues say what is wanted, with sub-issues, assignees and discussion. Drafts show who is working on each. See [Work with colleagues](../tasks/work-with-colleagues.md).
- **Rules you set.** Your own rules reach the Guide, the Planner, the AI author and the Coordinator. A change to a bank's shared rules is proposed, then accepted. See [Rules](../pages/rules.md).

## Stepping in at any moment

- **By hand:** **Edit** on any question opens the [editor](../pages/editor.md), and the [plan](../pages/plan.md) page edits a plan section by section. A draft with only a plan can be written by hand (**Write it myself**), and any question can be changed with the AI (**Change with the AI**).
- **In the chat:** the chat is on every page. Ask for a change, a question, an explanation, or another page.
- **Pause and carry on:** **Stop** halts an assistant, **Finish later** leaves a waiting one for later, and **Carry on with the AI** picks a draft up where it stopped.
- **Change how the assistants work:** their model, whether each one is on, their instructions and their reference pages. See [Change what the assistants do](../tasks/change-what-assistants-do.md).
