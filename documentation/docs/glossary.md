---
description: The app's words, STACK's and git's, one line each, with links to STACK's documentation for the full story.
---
# Glossary

The words you meet in the app, one line each. In the app, the same line shows when the pointer rests on a word; buttons and boxes have a line of their own. For STACK's own words, the full story is in [STACK's documentation](https://docs.stack-assessment.org/en/Authoring/).

## Words on the screen

<!-- BEGIN hints.json: made by python tools/build_docs.py; change a word in webapp/web/src/shell/hints.json -->

### Plan

What the question should do, in words: its goal, how it's built, what varies, how it's marked, what students are told. The AI builds from it.

### Build

The AI author writes the question in STACK from the plan, and STACK checks it.

### Review

The Planner, with pretend students, tries the draft; then you decide whether it goes into your bank.

### In progress

Questions and quizzes started but not in your bank yet: yours, the AI's, and colleagues'.

### Issues

The bank's GitHub issues: work asked for by you or a colleague, who is on each, and the drafts that answer it.

### Assistants

The assistants that write questions and the steps between them: what each does, and how to change it.

### Rules

Your standing instructions for every assistant, in every bank or in this one.

### Instructions

What each assistant reads before it works: the app's text, with your changes on top.

### Your materials

Your notes and files, which the assistants can read when they write questions.

### Check with STACK

Runs the question on STACK: several variants, and every question test.

### Runs in STACK

STACK can show the question as it stands. Its question tests are tried next, or when you press Check with STACK.

### Checked, ready to add

STACK ran several variants and every question test, and all went as expected. Add to bank won't check it again unless you change it.

### STACK can't show it

STACK refuses the question as it stands, so no student could open it. The reason is in the preview.

### Variant

One version of a randomised question: each student gets one, with its own numbers.

### Question variables

STACK's code (Maxima) that picks each student's numbers and works out the answers.

### Potential response tree

How STACK marks an answer: a chain of tests, each giving a score and feedback.

### Feedback variables

STACK's code run on the student's answer before the tests, to work out what they compare.

### Auto-simplify

Whether Maxima tidies expressions on its own (2+3 becomes 5) before the tests compare them.

### SAns

What the test checks: usually the student's answer.

### TAns

What it is compared with: usually the teacher's answer.

### Question note

A line that tells the variants apart (their numbers, say), so results can be compared variant by variant.

### Deployed variants

The variants fixed in advance for Moodle; with none, STACK picks one at random for each student.

### Question tests

Answers STACK tries every time the question is checked, each with the mark it must get.

### Answer test

How the student's answer is compared with the teacher's: equal in any form, factorised, close enough as a number, ...

### AlgEquiv

Answer test: right when the answer equals the teacher's, in any form.

### FacForm

Answer test: right when the answer equals the teacher's and is factorised.

### EqualComAss

Answer test: right when equal to the teacher's up to the order of + and ×, with nothing worked out.

### CasEqual

Answer test: right when it is the teacher's expression once Maxima has tidied both.

### NumAbsolute

Answer test: right when the number is within a fixed distance of the teacher's.

### NumRelative

Answer test: right when the number is within a percentage of the teacher's.

### Quiet

Yes hides the test's own automatic feedback from the student.

### Mod

How this branch changes the score: = sets it, + adds to it, - takes it away.

### Answer note

A label STACK records for this route, so you can see later which mistake each student made.

### Penalty

Marks taken off for each wrong try before the right one, when students can try again.

### PRT

Potential response tree: how STACK marks an answer, a chain of tests, each giving a score and feedback.

### node

One test in the marking: it checks the answer, gives marks and feedback, and says which test comes next.

### dead branch

A route in the marking that no answer can ever reach.

### dead node

A test in the marking that no answer can ever reach.

### dummy node

A test in the marking that changes nothing, left over from a draft.

### qtest

A question test: an answer STACK tries every time the question is checked, with the mark it must get.

### qtest_verdicts

Your answer, for each question test the build flagged: is its mark what you want, or a mistake?

### forbidwords

Words the student may not type in this answer box, such as a function that would give the answer away.

### Forbidden words

Words the student may not type in this answer box, such as a function that would give the answer away.

### follow-through

A later part marked right when it is done correctly from an earlier wrong answer: the error counts once.

### glider

A point on an interactive graph that the student drags along a curve or a line.

### simp:false

Maxima leaves expressions as typed (2+3 stays 2+3) instead of tidying them before the tests compare.

### reference sheet

A page of STACK documentation the AI author reads before it writes the question.

### Community question

A question shared with the open bank, with its description, so everyone's search can find it and start from it.

### Private question

A question that stays in your bank: only the people who work on the bank see it. Every question is private until you share it.

<!-- END hints.json -->

## Words of the app

### Bank

Your questions, with every version of each one: on this computer only, or on GitHub, where colleagues can work on it too. See [Banks, drafts and versions](concepts/banks-and-versions.md).

### Linked to Moodle

A bank that Moodle's gitsync plugin keeps in step with a Moodle question bank. The app doesn't move its questions, because Moodle tracks them by file; deleting one works, and Moodle's next sync offers to delete it. See [Moodle](concepts/moodle.md).

### Category

A folder in the bank, written the way Moodle writes it: "algebra / linear".

### Version

Each change that went into the bank, numbered the way Moodle numbers them: v1 is the oldest. A draft added to the bank is one version, however many times it was saved.

### Draft

A change that is saved but not in the bank yet. Colleagues and downloads keep getting the bank's version until the draft goes in. On GitHub, a draft is a branch with its pull request.

### Add to bank

Makes the draft the bank's current version. STACK checks it first.

### Batch

An issue with several questions, run together: one Planner for each question, with the Coordinator keeping them in step. See [Run a batch](tasks/run-a-batch.md).

### Batch plan

A batch's own plan: what every question shares, then a row for each question with its aim and, when the batch works from a document, its pages. Every Planner reads it; you approve it before the batch starts. See [A batch](pages/batch.md).

### Quiz

A list of the bank's questions saved together. Moodle can't import a quiz, so the app gives you its questions as one file and the steps to build the quiz in Moodle.

### The assistants

The Guide, the Coordinator, the Planner, the Reference picker, the AI author, the Tricky student and the Typical student, each with one job. See [The assistants](concepts/assistants.md).

## Words of git and GitHub

The app keeps every bank in git, the version-control system programmers use, on GitHub. You rarely need these words in the app itself, but you meet them on GitHub.

### Branch

A separate line of changes in a bank, kept apart from the bank until it is merged. Each draft is one branch.

### Commit

One recorded change in a bank's history. Saving a draft records one.

### Pull request

GitHub's request to bring a branch into the bank, where people can see and discuss the change. Each draft has one.

### Merge

Bringing a branch into the bank. **Add to bank** does it for a draft.

## Words of STACK and Moodle

### STACK

The system that runs maths questions in Moodle and marks students' answers with computer algebra. The app checks every question on a STACK server. See [STACK in this app](concepts/stack.md).

### Maxima

The computer algebra system STACK uses to work out answers and compare them. See [STACK's introduction to Maxima](https://docs.stack-assessment.org/en/CAS/Maxima_background/).

### Moodle

The learning platform where your students take the questions. The app never connects to it: you import a file the app gives you. See [Moodle](concepts/moodle.md).
