---
description: How to write a question by hand, step by step. You open the short form from + New question, write the text, the right answer and the usual mistakes, Check with STACK, then Save draft or Add to bank. No AI key is needed.
---
# Write a question by hand

You write the question yourself, in a short form or in one laid out like Moodle's, with the student preview beside it. No AI key is needed, and nothing is charged.

1. **Start.** Click **+ New question** in the top bar and choose **Write it myself** ([New question](../pages/new_question.md)). The form opens at once; its name and its category are at the foot, already filled in, to change if you like.
2. **Write the question.** In the [short form](../pages/blank_question.md#the-short-form):
    - **What the student reads**: `Solve {a}x + {b} = {c}.` A name in braces is a number that changes from student to student.
    - **The right answer**: `({c}-{b})/{a}`.
3. **Add the usual mistakes.** **A usual mistake** takes the wrong answer, such as `({c}+{b})/{a}`, and what you tell the student who gives it.
4. **Look at the numbers.** Each starts at `2..9`; write another range or a list if you want.
5. **Try it.** Answer in the preview as a student would, with **Check**, **New variant** and **Fill in correct answers**.
6. **Check with STACK.** It runs the question on several [variants](../glossary.md#variant) with every question test, and says what it found.
7. **Save or add.** **Save draft** keeps it as a [draft](../glossary.md#draft) to finish later. Find it in **In progress**. **Add to bank** puts it in your bank: STACK checks it first and runs its own tests on every variant the check tries.
8. **Into Moodle.** The Next bar offers **Download for Moodle** ([Get questions into Moodle](get-into-moodle.md)).

!!! note "You decide"
    The question goes into your bank only when you click **Add to bank**. If its own tests fail, they are listed, and you choose: fix it, or **Add anyway**.

## Start from a question you have

On a question's page, **⋯** › **Make a copy** opens a new question that starts as that one. Give it its name, take out any tag it shouldn't have (they come along), change its words or any of its fields, and save it. The one you copied stays as it is.

## When the short form isn't enough

**All the fields**, at the top of the form, shows the same question laid out like Moodle's form, and there you can change everything:

- **Question variables** and any random values ([Question variables](https://docs.stack-assessment.org/en/Authoring/Variables/));
- another answer box: type `[[input:ans2]]` in the question text; another marking tree: `[[feedback:prt2]]`;
- the marking: in **Potential response tree**, open a node to choose its answer test, scores and feedback; **Add node** adds a test ([Potential response trees](https://docs.stack-assessment.org/en/Authoring/Potential_response_trees/));
- **Question tests**: an answer, and where each tree should end. STACK tries them at every check.

The AI is one click away if you want it: on the draft's page, **Carry on with the AI** hands the question to the Planner.

## See also

- [The editor](../pages/editor.md), for every part of the form
- [STACK in this app](../concepts/stack.md), [STACK's authoring guide](https://docs.stack-assessment.org/en/Authoring/)
