# What to work on next

The round's first page to read. Worst for a newcomer first. Delete a line when it is measured as fixed.

## Waits for Michele's yes: the assistants' instructions (drafts in `rounds/2026-12-28.md`)

- In a batch, a Planner asks "is this the right topic?" of a question the batch already describes.
- A Planner that finds a fault asks whether to fix it, instead of fixing it.
- Nobody can change or remove "Correct answer, well done.": the AI author has no field for it, and the Planner promises it.
- A point typed as (x, y) is refused: the author makes the answer a list, [x, y].
- A question made on its own is named from the first words of its description.

## Seen in the first round, not fixed

- No way back to an earlier version of a draft ("put it back as it was").
- When a Planner decides to give a question up, the page asks only whether to delete the draft: there is no "no, go on".
- No idea of how long a build takes.
- Words not understood: Planner, Coordinator, sub-issue, PRT, node, "Form only", "Silent marks".
- After a restart, a finished question is a draft to add, but its review can't be opened again.

## Reported by people

- **A question's options (matrix brackets...) can't be changed through the AI** (an IDEMS colleague, #85).

## Ben Davies's pipeline against his own instructions (read 2026-12-28, not fixed)

- **When STACK is down it goes on, and pays for it.** His rule: "pause and say so". Ours sends the refused connection
  back to his author as a failed check, up to three times. Seen in a real run.
- **A question that used its three rounds to pass the checks can't be revised.** His kit gives the reviewer up to two
  revisions of their own; ours counts them with the author's three (`agents/ben_pipeline.py`, `build_ben`).
- To check: several questions at once share his one `project/` folder; his kit runs one agent at a time.
- Never yet done: a whole question through it, in the app. T13.

## Said by testers in November, not checked since

- The Guide said questions were in the bank when they were not.
- A fix approved at the review was not in the bank's version.
- "Carry on with the AI" answered "That draft isn't open in this bank any more".
- "Start working on it" began before the name and the category could be set.
- More than a minute of "Planner is thinking" with nothing to see.

## Projects: designed with Michele first, one at a time

1. **Lightning** (#79): one agent, the question on screen in seconds, the checks after it. T02, T03, T04.
2. The Guide does whatever is asked (#79). T10, T14.
3. The assistants go online, asking the first time.
4. Pipelines a person makes: copy ours, add agents, arrows and checks, try, use. T12.
5. Bring your own bank: any repo, a Moodle file, Moodle itself (#86). T06.
6. Later, not now: point at a repo that holds a pipeline and use it. Ben Davies's (T13) is the first example.
