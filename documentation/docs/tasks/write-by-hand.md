---
description: How to write a question by hand, step by step. You open the blank form from + New question, write the text and the model answer, add question tests, Check with STACK, then Save draft or Add to bank. No AI key is needed.
---
# Write a question by hand

You write the question yourself, in a form laid out like Moodle's, with the student preview beside it. No AI key is needed, and nothing is charged.

1. **Start.** Click **+ New question** in the top bar and choose **Write it myself** ([New question](../pages/new_question.md)). Give it a **Question name** if you like, choose its **Category**, and click **Open the form**.
2. **Write the question.** The [blank form](../pages/blank_question.md) starts with one answer box, ans1, and one marking tree that compares it with the model answer `ta1`.
    - In **Question text**, write what students see.
    - In **Question variables**, define `ta1` and any random values ([Question variables](https://docs.stack-assessment.org/en/Authoring/Variables/)).
    - To add another answer box, type `[[input:ans2]]` in the question text. To add another tree, type `[[feedback:prt2]]`.
3. **Set the marking.** In **Potential response tree: prt1**, open a node to choose its answer test, scores and feedback. **Add node** adds a test ([Potential response trees](https://docs.stack-assessment.org/en/Authoring/Potential_response_trees/)).
4. **Add question tests.** In **Question tests**, click **Add a question test**: an answer, and where each tree should end. STACK tries them at every check.
5. **Try it.** Answer in the preview as a student would, with **Check**, **New variant** and **Fill in correct answers**.
6. **Check with STACK.** It runs the question on several [variants](../glossary.md#variant) with every question test, and says what it found.
7. **Save or add.** **Save draft** keeps it as a [draft](../glossary.md#draft) to finish later. Find it in **To do › In progress**. **Add to bank** puts it in your bank: STACK checks it first and runs its own tests on every variant the check tries.
8. **Into Moodle.** The Next bar offers **Download for Moodle** ([Get questions into Moodle](get-into-moodle.md)).

!!! note "You decide"
    The question goes into your bank only when you click **Add to bank**. If its own tests fail, they are listed, and you choose: fix it, or **Add anyway**.

The AI is one click away if you want it: on the draft's page, **Carry on with the AI** hands the question to the Planner.

## See also

- [The editor](../pages/editor.md), for every part of the form
- [STACK in this app](../concepts/stack.md), [STACK's authoring guide](https://docs.stack-assessment.org/en/Authoring/)
