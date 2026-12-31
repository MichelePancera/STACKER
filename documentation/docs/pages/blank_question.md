---
description: The page that + New question › Write it myself opens. Its short form makes a STACK question from a text, its right answer and the usual mistakes, with no AI; All the fields is the form laid out like Moodle's. What each box takes, and how Save draft and Add to bank work.
page: blank_question
---
# A new question, by hand

You reach this page from **+ New question** › **Write it myself**, from **Write it myself, without AI** on the [Overview](overview.md), or from **Write it myself** on a draft with nothing written in it. It has two forms, and no AI in either. (With **Quick**, the AI fills it in: [below](#while-the-ai-writes-it).)

- **Short form**: you write the text and the right answer, and the question is made as you type.
- **All the fields**: [the editor](editor.md), laid out like Moodle's own form, with the question variables and the response trees (PRTs), for what the short form can't say. The page opens on it if you said that you have written STACK questions before (**Settings › Display** changes it).

![The short form: What the student reads, The numbers that change, The right answer with a usual mistake, and the student preview beside it.](../assets/screens/blank_question.png)

## While the AI writes it

With **Quick**, on New question or asked for in the chat, this page fills in by itself while the question is written:

- **The form**, locked, in the order the parts are written. **Show all the fields** works meanwhile. The part being written is marked **being written**, the others **written**.
- **The preview**: first the text, then the text with STACK's values, and the question itself as soon as it works in STACK.
- **The steps**, over them: the questions like it found in the banks, the writing, and the trying in STACK, with the answers tried and the marks they got. Click one to see what is behind it. Teal is under way, green is done, dashed is still to come. If STACK finds something wrong, the step says what, and that the author is putting it right.
- **How far it is**: a line that fills, which step it is at, the time so far, and how long your last ones took. It is full only when the question is yours to change.

When it is done the page is that question's [editor](editor.md), unlocked: as soon as it works in STACK, about half a minute for a simple one, it is saved as a draft and yours to try, change or add. If its author still has a detail to put right, **A second look is going on** shows at the top; what it finds comes in by itself, unless you have started changing the question. You can leave meanwhile: the words **Guide working** at the top bring you back, and **Stop** beside them stops it. If it still doesn't pass STACK's tests after three tries, it is kept all the same as a [draft](../glossary.md#draft), and the chat says what is wrong.

## The short form

- **What the student reads**: the question, as you would write it on the board. A line is a paragraph.
    - A name in braces is a **number that changes** from student to student: `Solve {a}x + {b} = {c}.` The button **Insert a number that changes** puts the first one where the cursor is.
    - Maths is found by itself. To say where it is, put it between dollars, in LaTeX: `$\sqrt{x}$`. There too `{a}` is a number that changes: `$\frac{{a}x+1}{2}$`. Alone in LaTeX's own braces it needs its own pair: `$\frac{{a}}{2}$`, since `$\frac{a}{2}$` is the letter a.
    - With more than one answer, `[[ans1]]` and `[[ans2]]` say where each box goes. Without them the box comes at the end.
- **The numbers that change**: what each can be. A range (`2..9`, `-5..5 not 0`), a list (`2, 3, 5`), or worked out from the others (`a*b`). **Leave some out** takes a condition, such as `b # c` (b different from c).
- **The right answer**: **They type it** or **They choose it**.
    - Typed: write it as you would type it, `({c}-{b})/{a}`. Beside it, how it is checked: right in any form, or expanded, factorised, in lowest terms, close enough, with so many decimal places or significant figures. A right value in the wrong form, or rounded wrongly, gets half marks.
    - Chosen: the options, a tick on the right one (or more than one), and what to tell a student who picks each.
- **A usual mistake**: the answer a student reaches by it, and what you tell them. Every other wrong answer gets **What any other wrong answer is told**.
- **Another answer box**: a second box, with its own right answer.
- **Worked solution**: optional. Without one, students are shown the right answer.
- **Question name** and **Where it goes in your bank**, at the foot: the name comes from the text unless you write one, and the [category](../glossary.md#category) is the one you used last. All the fields has them too.

STACK works the answers out for the numbers as you write, and the [preview](editor.md) follows. The line at the bottom says how many versions there are: up to ten, each with its own numbers. What doesn't work is said beside its box, for example a mistake that is the right answer for some numbers.

**All the fields** shows what the short form made: the variables, the marking tree, one [question test](../glossary.md#question-tests) for the right answer and one for each mistake. You can go back and forth until you change a field there: from then on the short form would write over your change, so it is switched off.

## All the fields

It starts as a new STACK question in Moodle starts:

- **Question text**: one answer box, ans1, and the place its feedback appears;
- **Input: ans1**: an algebraic answer box whose model answer is `ta1`;
- **Potential response tree: prt1**: one [node](../glossary.md#node) that compares ans1 with `ta1` using AlgEquiv, scoring 1 if true and 0 if false;
- **Question variables**: empty. This is where you define `ta1`, for example `ta1: 2*x;` ([Question variables](https://docs.stack-assessment.org/en/Authoring/Variables/)).

Nothing is red, and the form doesn't say whether it runs in STACK until your first edit or **Check with STACK**. While `ta1` isn't defined, the page says "ta1 isn't defined yet: define it in Question variables, or write the model answer itself in the answer box and in node 1." A question with no text says "A question needs its text before it goes in your bank: write it in Question text."

## Buttons

On the short form, **Add to bank** is all you need. STACK checks the question while you read it over, so it goes straight in. **Save draft** keeps it for later. Behind **⋯**: **Check with STACK, without adding it**, and **Download for Moodle**. On **All the fields**, the same buttons as in [the editor](editor.md).

- **Save draft**: the first save makes the question's [draft](../glossary.md#draft) in your bank, and the page moves to that draft (from the short form, to its page; from All the fields, to its editor). Nothing is saved before it.
- **Add to bank**: adds the question straight away. If STACK hasn't finished checking it, with its [question tests](../glossary.md#question-tests) on several variants, it waits for that. From the short form you land on [the question's page](question.md), as students see it, with its Next bar; from All the fields, on the question's editor. From then on **Edit** opens all its fields: the short form is only for a new question.

!!! note "You decide"
    The question goes into your bank only when you press **Add to bank**. Until then you can leave it as a draft with **Save draft** and finish it later from **In progress**.

## Next

After **Add to bank**, the Next bar says that it is in your bank, with **Download for Moodle**, **Edit** (or, from All the fields, **Open it in your bank**) and **Write another**.

## See also

- [Write a question by hand](../tasks/write-by-hand.md)
- [STACK's authoring guide](https://docs.stack-assessment.org/en/Authoring/)
