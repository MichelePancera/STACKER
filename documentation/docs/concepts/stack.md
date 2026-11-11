---
description: What the app does with STACK (checking, the student preview, the STACK server), with links to STACK's own documentation for the rest.
---
# STACK in this app

[STACK](../glossary.md#stack) runs maths questions in Moodle: it gives each student their own numbers and marks their answers with computer algebra. STACK has its own [documentation](https://docs.stack-assessment.org/en/Authoring/). This page covers only what the app does with it.

## What the app uses STACK for

- **Check with STACK** runs the question on STACK: several [variants](../glossary.md#variant), and every [question test](../glossary.md#question-tests).
- **The student preview** shows the question as a student sees it, with real marking: type an answer, press **Check**, see the mark and the feedback.
- **Add to bank** checks the question on STACK before it goes in.
- **The AI author's builds**: STACK checks every attempt, and its students try the draft on STACK too.

## Which STACK server

**Settings › STACK** chooses the server that checks your questions: IDEMS's (recommended, nothing to install), Edinburgh's (a demo server, for trying things out), or your own. Only the question and the test answers go to the server, never student data.

When the server isn't answering, writing and editing by hand still work. Checking, the student preview and builds wait until it is back.

## The parts of a question

The [editor](../pages/editor.md) is laid out like Moodle's STACK form. Each part in one line, with STACK's page on it:

| Part | In one line | STACK's documentation |
|---|---|---|
| Question variables | The code that picks each student's numbers and works out the answers. | [Variables](https://docs.stack-assessment.org/en/Authoring/Variables/) |
| Question text | What the student reads, with the answer boxes in it. | [CASText](https://docs.stack-assessment.org/en/Authoring/CASText/) |
| Inputs | The answer boxes and how each one reads what is typed. | [Inputs](https://docs.stack-assessment.org/en/Authoring/Inputs/) |
| Potential response trees | How each answer is marked: a chain of tests, each with a score and feedback. | [Potential response trees](https://docs.stack-assessment.org/en/Authoring/Potential_response_trees/) |
| Answer tests | How an answer is compared with the teacher's. | [Answer tests](https://docs.stack-assessment.org/en/Authoring/Answer_Tests/) |
| Question note | A line that tells the variants apart. | [Question note](https://docs.stack-assessment.org/en/Authoring/Question_note/) |
| Question tests | Answers STACK tries every time, each with the mark it must get. | [Testing](https://docs.stack-assessment.org/en/STACK_question_admin/Testing/) |

## See also

- [Glossary](../glossary.md): STACK's words, one line each.
- [Check with STACK, by hand](../tasks/write-by-hand.md)
