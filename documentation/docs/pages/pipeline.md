---
description: The Assistants page shows each pipeline, ours, Small steps, Finest and the Ben system demonstration, as boxes and arrows, how it plans and builds, which one is in use, and where you switch each assistant on or off and choose its model and thinking effort.
page: pipeline
---
# Assistants

The Assistants page shows the [assistants](../glossary.md#assistants) that write questions with you, how each one passes the work on, and the code between them. There are five pipelines, five ways of working: **Careful**, **Analyze**, **Small steps**, **Finest** and **Ben system (demonstration)** (see [The assistants](../concepts/assistants.md#the-four-ways-to-work)). Open it from **Settings** (the gear): **Assistants**, under For experts. Its tabs are **Assistants**, **Instructions**, **Reference pages** and **Rules**.

![The seven assistants as boxes joined by arrows, each box with its on/off switch, its model and its thinking effort.](../assets/screens/pipeline.png)

## What it shows

The page opens **As a list**: a card for each assistant, with its name, what it does, its model and its thinking effort. That is all you need to change one. **As a diagram, for experts** shows the same assistants as boxes joined by arrows, with the code between them and how the pipeline works step by step; the page remembers which you chose. The boxes, the canvas, the marks, the side panel, **How it works** and **Who passes what**, below, are in the diagram.

- **A tab for each pipeline**: **Careful**, **Analyze**, **Small steps**, **Finest**, **Ben system (demonstration)**, and any you [made yourself](../tasks/make-your-own-pipeline.md). The one new questions use is marked **In use**. Opening a tab only shows that pipeline; it changes nothing. Under the tabs, what the pipeline does in a sentence, and whether it is in use.
- **The boxes**: one per assistant, from left to right in the order the work flows, joined by arrows. Each arrow says what passes along it. An arrow over the top skips an assistant; one underneath goes back to an earlier one.
- **The canvas** the boxes sit on: at 100% they run past the right edge. Drag it to move around; hold Ctrl and turn the wheel to zoom where the pointer is.
- **In each box**, in the desktop app:
    - the assistant's name, which opens what it is told on [Instructions](agents.md);
    - its switch, **On** or **Off**, or **Always on** for the Guide, the Planner and the Reference picker;
    - one line on its job or, while it is off, what happens without it;
    - its model and its thinking effort, as two menus;
    - **Instructions**, with how many of its parts are your own copy ("· 2 yours");
    - a **mark** when code runs on what that assistant writes, or you come in there (below).
- **The marks**, on a box or on an arrow, by its words: what happens there besides the assistants.
    - A gear and a number: how many steps of code run there, with no model, for example the 23 checks and mends on what the AI author writes.
    - A person: where you come in. In the waiting colour, the run **waits for you** there (a plan to approve, a review to decide); otherwise **you can step in** while it runs (a note to the AI author, Stop).
    - A pipeline whose code isn't listed yet (Ben system) says so under the canvas.
- **The side panel**, beside the canvas, when you open a mark:
    - **Where you come in**: each moment, whether it waits for you, what you can do, and the buttons the conversation page shows then;
    - the code, in groups in the order it runs (**Reading the reply**, **Tidying**, **Checks before STACK**, **STACK's engine**, **After the build**), each step with what it does, its kind (**mends**, **sends back**, **warns**, **calls STACK**, **records**, **writes**) and where its code is. A step a code tool turns on shows **Off in this pipeline** when the pipeline doesn't turn it on. A **house rule** (a check of what makes a good question, such as no silent marks) can be switched off by a pipeline's own file; it then shows **Switched off by this pipeline**, and the Planner is told at the review that it wasn't checked. A step marked **every pipeline's builds run it** is one of the checks every pipeline gets, whoever writes the draft: the checks before STACK, STACK's engine and the record for the review. Everything else is a code tool, which a pipeline turns on or not.
    - under a step that checks against a **list**, the list: what it is, **Ours** or **Yours**, how many entries, and **See the list**. The lists: what to use instead of a forbidden function, the words that mean a text isn't finished, the answer tests that look only at the form, and the other forms of the model answer the build tries. STACK's own facts (the names it forbids, its functions' arguments) are not lists you can change.
    - under each check the build runs on the AI author's fields (nothing out of place, forbidden names, functions called rightly, +c, silent marks, form-only full marks, matrix feedback, answers read too early), **Its code**, folded: the code, **Ours** or **Yours**, and an assistant's proposed change if there is one. In the desktop app you can change it; elsewhere a change to the code is a pull request to the project.
- **How it works**, under the boxes: what no box shows.
    - **Planning** and **Building**: how the pipeline plans a question with you and how it builds it, step by step, each with **Its settings** folded underneath (how many rounds, which answer boxes, ...).
    - **Code between the assistants**, folded: the code tools the pipeline turns on. They use no model: they mend or check what an assistant wrote, for example **Tidy the Maxima**.
- **Who passes what**, folded: the same arrows as a list, for example "**Guide** → **Planner**: one question". An arrow that can't run while an assistant is off says so. You can't change the arrows here.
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
  Planner -->|its description, checked after a hand edit| Keeper[Description keeper]
```

The jobs: the **Guide** answers in the chat and hands work on; the **Coordinator** runs an issue with several questions as a [batch](../glossary.md#batch), one Planner for each; the **Planner** plans a question with you and reviews every [draft](../glossary.md#draft); the **Reference picker** chooses the [reference sheets](../glossary.md#reference-sheet) the AI author reads; the **AI author** writes the drafts; the **Tricky student** looks for answers a draft marks wrongly; the **Typical student** makes the usual mistakes and judges the feedback. The **Description keeper** runs in no build: when a question you changed by hand goes into the bank, it checks whether its description still fits and proposes small changes, which you apply or leave (see [the editor](editor.md)). The **Analyze** pipeline is Careful with an analysis in front, and you can use it like any other: once it is the one in use (**Use this one** below), ask the chat to analyse a bank, and its **Bank organizer** groups the questions with you (units, quizzes, a course; each group a sequence or a set); a **Group reviewer** for each group reviews it and passes its questions to the **Analysis reviewer** and the group to the **Gaps reader**, which also looks at the whole set for what is missing. The fixes and new questions you choose go to a batch: the Coordinator, a Planner and an AI author for each question, as in Careful.

## Buttons

- **As a list** / **As a diagram, for experts**: the two ways to show the assistants.
- A pipeline's tab: shows its boxes, arrows and how it works.
- **Use this one**, under a pipeline that isn't in use: from then on, the questions you start are planned and built with it, and it is chosen wherever **How should it work?** is asked. Quick, chosen there, has no pipeline.
- **Make a copy to change**: a pipeline of your own, marked **Yours**, that starts as this one. See [Make your own way of working](../tasks/make-your-own-pipeline.md).
- **Bring one in…**, beside the tabs: adds a pipeline saved as a file with **Save as a file**. Choosing one that other people share is in the works.
- In a pipeline of your own:
    - its **name** and **what it is for**, saved when you leave the box;
    - in each assistant's box, its model, effort and switch **in this pipeline**. **As usual** leaves your own settings;
    - **Instructions**, in a box: what the assistant is told in this pipeline only;
    - **Change how it works**, under the boxes: the settings of how it plans and builds, the code between the assistants and the house rules, each with a tick;
    - **Save as a file**, to keep it or give it to somebody, and **Delete**.
- A **mark** on a box or an arrow: opens its side panel; **Close**, or Escape, shuts it.
- **Change it**, under a list: the list in plain lines, one entry a line. **Save as yours** keeps your copy, used on this computer from the next check; a list that isn't in the right shape is not saved, and the panel says what is wrong. **Back to ours** deletes your copy. You can also ask the Guide in the chat to change a list; it shows the change with **Undo**.
- **Change the code**, under **Its code**, in the desktop app: the check's code in a box. **Save as yours** keeps your copy only if it loads and answers on every sample draft in a few seconds; then it says where yours finds something different from ours on those drafts. Your copy runs instead of ours on this computer; if it stops on a draft during a build, ours checks that draft and the progress says so, and the Planner is told which checks ran as your code. **Back to ours** deletes your copy.
- **Accept** / **Discard**, under **Its code**, when an assistant proposed a change you asked for in the chat: nothing runs until you accept it, and accepting goes through the same check as **Save as yours**.
- **Zoom out** and **Zoom in**: one step smaller or bigger, between 40% and 150%; the size shows between them. **Show all**: the whole pipeline in view at once.
- **On** / **Off**: switches the assistant for the next conversation. With the **AI author** off, you write by hand and a build only checks your draft with [STACK](../glossary.md#stack). With a student off, the review goes ahead without its findings. With the **Coordinator** off, the Guide hands over one question at a time, and a batch's page still runs by hand.
- The model and thinking effort menus: saved at once, for new conversations. A Claude, Grok, OpenAI or OpenRouter model (the open ones, such as GLM and Qwen, come through OpenRouter) can't be picked until you add its provider's key, and the menu says which key it needs. The models whose key or address Settings can't keep yet (DeepSeek's own, a Qwen on your own server, a Gemma on your computer) say "coming later". A model that takes no effort shows "no effort setting".
- **Back to default**: beside "Your choice · differs from the default", when you moved an assistant off its recommended model or effort. It puts both back.
- The assistant's name, or **Instructions**: opens that assistant's parts on [Instructions](agents.md).
- In **For all assistants**:
    - **Prompt caching (Anthropic models only)**: **5 minutes** or **1 hour**. See [Costs and AI keys](../concepts/costs-and-keys.md).
    - **Back to recommended**: every assistant's model and effort as recommended.
    - **Questions at once**: how many questions of a batch run at the same time (1 to 20); the others wait their turn. It applies to the next question a batch starts.

!!! note "You decide"
    Which assistants run, on which model and how hard they think. The recommended setup is a starting point: change it here, or ask the Guide in the chat to switch an assistant on or off.

## Small steps

Small steps asks a small, cheap model only for what a teacher would decide, on one short form, and code does the rest; one day the model can be one you run yourself. It is new: it is still being measured, and ours stays the default.

- **Planning**: Small steps' Planner leads the talk over the plan's form and asks you one thing at a time: what the question tests, then its parts, then what is still missing, then the whole plan for your yes. Four small assistants share the work: the plan drafter proposes, the plan router reads what kind of message you wrote, the plan listener writes your words into the plan, and the plan voice writes the question to you. **Build it** takes the plan as it stands.
- **Building**: the Form filler writes one form: the values that may be drawn, the text, the right answers, the usual mistakes with what to say to each, the worked solution. Code computes the form in STACK, keeps the variants that work, and writes the answer boxes, the PRTs and the test cases. What is wrong goes back named by its line of the form, and only that line is written again. The blind solver then answers two variants as a student would.
- **Small steps, first version**: the earlier way, still here to compare or go back to. The Maxima author writes the variables, the right answers and the mistakes; the text author writes what the student reads; the diagnostician says whose a failure is. It is slower and costs more.
- **What stays ours**: the review after the build is the Planner's, as in ours. A change to a question already in your bank, and a question with an answer box Small steps can't make yet, are planned and built by ours.
- A plan you change by hand while Small steps' Planner talks with you is kept as you wrote it, and **Build it** builds it: the Planner can't read a plan edited by hand yet.

## Finest

For a question that has to be as good as it gets, when cost and time come second. Planning and the review are Careful's; the build is different.

- **Writing**: a stronger AI author writes the question, told what an excellent one is.
- **The exam**: the examiner sees what a student sees and never how the question marks. It writes what students will type, right and wrong, and what each answer deserves; STACKER types it all into STACK. When a mark isn't the one expected, the marking judge says who is wrong.
- **Reading it again**: the author reads every answer with its mark and the feedback the student got, mends what is unfair and improves the teaching. Then comes a second exam, on other variants, and the version with the fewest faults is kept.
- **What is different**: the exam takes the place of the practice students. It takes 6 to 10 minutes and 1 to 1.5 dollars, about five times Careful, and needs a key for Claude to work as it was measured.
- A change to a question you already have is made, examined and mended; nothing else is improved unasked.

## Ben system (demonstration)

Ben Davies's STACK Authoring Toolkit, run inside STACKER, to show that another team's system can be one of ours. His four roles keep his own instructions, read from his kit; STACKER adds the chat, the review, the students and your bank. It is a demonstration: it may be removed.

- **Before it runs**: someone fetches his kit once on this computer, with `python tools/fetch_ben_kit.py`. Without it, the pipeline says so and builds nothing.
- **Planning**: your words are its source material. Ben's planner writes a plan in his format; you answer it, or approve it with a yes or **Build it**.
- **Building**: Ben's author writes the question and runs his checks until they pass; STACKER runs them again, and a failure goes back to it. Ben's reviewer goes through his checklist, fixes small things itself and sends the rest back. Ben's enricher, off unless you switch it on, then improves the feedback.
- **What is different**: no Moodle. His kit publishes to Moodle at the end; here the question goes to your review and your bank, and to Moodle's import file.

## Next

- [Instructions](agents.md), to read or change what one assistant is told.
- [Rules](rules.md), for your standing instructions to the assistants.
- [Settings › AI keys](settings.md#ai-keys), to add the key a model needs.

## See also

- [The assistants](../concepts/assistants.md)
- [Change what the assistants do](../tasks/change-what-assistants-do.md)
- [Costs and AI keys](../concepts/costs-and-keys.md)
