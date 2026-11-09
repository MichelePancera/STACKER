---
description: The Assistants page shows the seven assistants as boxes, who passes what to whom, and where you switch each one on or off and choose its model and thinking effort.
page: pipeline
---
# Assistants

The Assistants page shows the [assistants](../glossary.md#assistants) that write questions with you, and how each one passes the work on. Open it with **Assistants** in the top bar. Its tabs are **Assistants**, **Instructions**, **Reference pages** and **Rules**.

![The seven assistants as boxes joined by arrows, each box with its on/off switch, its model and its thinking effort.](../assets/screens/pipeline.png)

## What it shows

- **The boxes**: one per assistant, from left to right in the order the work flows, joined by arrows. Each arrow says what passes along it. An arrow over the top skips an assistant; one underneath goes back to an earlier one.
- **The canvas** the boxes sit on: at 100% they run past the right edge. Scroll the wheel over it to zoom in or out where the pointer is, and drag it to move around.
- **In each box**, in the desktop app:
    - the assistant's name, which opens what it is told on [Instructions](agents.md);
    - its switch, **On** or **Off**, or **Always on** for the Guide, the Planner and the Reference picker;
    - one line on its job or, while it is off, what happens without it;
    - its model and its thinking effort, as two menus;
    - **Instructions**, with how many of its parts are your own copy ("· 2 yours").
- **Who passes what**: the same arrows as a list, for example "**Guide** → **Planner**: one question". An arrow that can't run while an assistant is off says so. You can't change the arrows.
- **For all assistants**, folded, in the desktop app: prompt caching, **Back to recommended** and the batch limit.

Outside the desktop app the boxes have no switch and no menus, because the server's own settings file chooses the models.

```mermaid
flowchart LR
  Guide -->|one question| Planner
  Guide -->|an issue with several questions| Coordinator
  Coordinator -->|one Planner for each question| Planner
  Planner -->|the approved plan, and each new round| Picker[Reference picker]
  Planner -->|the decision, after the review| Guide
  Picker -->|the reference sheets to read| Author[AI author]
  Author -->|a draft that passes STACK| Tricky[Tricky student]
  Author -->|a draft that passes STACK| Typical[Typical student]
  Author -->|the build, for the review| Planner
  Tricky -->|its findings, for the review| Planner
  Typical -->|its findings, for the review| Planner
```

The jobs: the **Guide** answers in the chat and hands work on; the **Coordinator** runs an issue with several questions as a [batch](../glossary.md#batch), one Planner for each; the **Planner** plans a question with you and reviews every [draft](../glossary.md#draft); the **Reference picker** chooses the [reference sheets](../glossary.md#reference-sheet) the AI author reads; the **AI author** writes the drafts; the **Tricky student** looks for answers a draft marks wrongly; the **Typical student** makes the usual mistakes and judges the feedback.

## Buttons

- **Zoom out** and **Zoom in**: one step smaller or bigger, between 40% and 150%; the size shows between them. **Show all**: the whole pipeline in view at once.
- **On** / **Off**: switches the assistant for the next conversation. With the **AI author** off, you write by hand and a build only checks your draft with [STACK](../glossary.md#stack). With a student off, the review goes ahead without its findings. With the **Coordinator** off, the Guide hands over one question at a time, and a batch's page still runs by hand.
- The model and thinking effort menus: saved at once, for new conversations. A Claude or Grok model can't be picked until you add its provider's key, and the menu says which key it needs; the other providers' models in the list can't be picked in the app. A model that takes no effort shows "no effort setting".
- **Back to default**: beside "Your choice · differs from the default", when you moved an assistant off its recommended model or effort. It puts both back.
- The assistant's name, or **Instructions**: opens that assistant's parts on [Instructions](agents.md).
- In **For all assistants**:
    - **Prompt caching (Anthropic models only)**: **5 minutes** or **1 hour**. See [Costs and AI keys](../concepts/costs-and-keys.md).
    - **Back to recommended**: every assistant's model and effort as recommended.
    - **Questions at once**: how many questions of a batch run at the same time (1 to 20); the others wait their turn. It applies to the next question a batch starts.

!!! note "You decide"
    Which assistants run, on which model and how hard they think. The recommended setup is a starting point: change it here, or ask the Guide in the chat to switch an assistant on or off.

## Next

- [Instructions](agents.md), to read or change what one assistant is told.
- [Rules](rules.md), for your standing instructions to the assistants.
- [Settings › AI keys](settings.md#ai-keys), to add the key a model needs.

## See also

- [The assistants](../concepts/assistants.md)
- [Change what the assistants do](../tasks/change-what-assistants-do.md)
- [Costs and AI keys](../concepts/costs-and-keys.md)
