---
title: Question note
summary: The CASText field that DEFINES when two random variants count as the same — and why it must encode the randomisation.
covers: [concept:question-note]
source: on-demand/Authoring/Question_note.md
---

# Question note — cheat sheet

CASText field with one load-bearing job: **two question variants are equal if and only if their question notes are equal.** Statistics group student attempts by question-note equality.

## Silent-failure gotcha
- **Different question variables do NOT automatically mean different variants** — only the note decides. So the note **must encode whatever makes a variant distinct** (all randomised quantities). If you shuffle MCQ options or randomise values that the note omits, distinct variants silently collapse into one for reporting (and vice versa). This can't be automated — the teacher chooses what identifies a variant.

## Good practice
Put the actual question + answer in the note, so a teacher answering a student query sees both at a glance:
```
\[ \frac{d}{d{@v@}}{@p@} = {@diff(p,v)@} \]
```
Used when [deploying](../STACK_question_admin/Deploying.md) variants.
