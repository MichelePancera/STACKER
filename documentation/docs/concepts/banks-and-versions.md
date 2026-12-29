---
description: "How a bank keeps your questions: on this computer or on GitHub, with drafts that aren't in the bank yet, versions, and working with colleagues."
---
# Banks, drafts and versions

A [bank](../glossary.md#bank) is a folder of questions with every version of each one, so nothing is lost. It is kept in one of two places:

- **On this computer**: no account needed, and nobody else sees it.
- **On GitHub**: colleagues can work on it too, and you can have it on another computer. The app works on a copy here.

Everything below is the same in both, and **Put on GitHub** in [Settings › Banks](../pages/settings.md#banks) takes a bank from the first to the second. You never need to use git or GitHub yourself: the app does it, with your own GitHub sign-in.

## A draft, then the bank

An edit starts as a [draft](../glossary.md#draft): saved, but not in the bank yet. Downloads for Moodle and your colleagues keep getting the bank's own version until you press **Add to bank**. Then the draft becomes the question's new [version](../glossary.md#version).

```mermaid
gitGraph
  commit id: "v1"
  branch draft
  checkout draft
  commit id: "saved"
  commit id: "saved again"
  checkout main
  merge draft id: "v2: Add to bank"
```

- **Save draft** keeps your change as a draft, to finish later.
- **Add to bank** checks the question on STACK first, together with its [question tests](../glossary.md#question-tests). If one of the tests fails, the app lists them and you decide: fix the question, or **Add anyway**.
- Versions are numbered as Moodle numbers them: v1 is the oldest. A draft added to the bank is one version, however many times it was saved.

On GitHub, a draft is a [branch](../glossary.md#branch) with its [pull request](../glossary.md#pull-request), and **Add to bank** [merges](../glossary.md#merge) it.

## What the bank holds

Each question is a folder in its [category](../glossary.md#category), with the question itself, in the XML that Moodle imports, its description (the plan: what it is for, how it is built, how it is marked) and its log. The assistants read the description when you ask about a question.

Every question is stored in full, with every setting written out, so Moodle's import never fills a gap with its own default.

## Working with colleagues

- Everyone who works on a bank sees its drafts under **In progress**, with who is working on each one.
- **Issues** hold the work people ask for ("five questions on eigenvalues"), and who is assigned to it. See [Work with colleagues](../tasks/work-with-colleagues.md).
- Each person uses their own GitHub sign-in and their own AI key. Sharing a bank never shares either.

## A bank linked to Moodle

A bank can also be one that Moodle's gitsync plugin keeps in step with a Moodle question bank. The app shows it as [linked to Moodle](../glossary.md#linked-to-moodle). Its questions are one file each, and the app doesn't move them, because Moodle tracks them by file. Deleting works, and Moodle's next sync offers to delete each one. Keeping it in step with Moodle is the gitsync plugin's job, not the app's. See [Moodle](moodle.md).

## See also

- [The bank's questions](../pages/questions.md), [In progress](../pages/drafts.md), [Issues](../pages/requests.md)
- [Settings › Banks](../pages/settings.md), to add a bank
