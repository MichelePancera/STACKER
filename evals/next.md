# What to work on next

The round's first page to read. Worst for a newcomer first. Delete a line when it is measured as fixed.

## Reported by people

- **A question's conversation inside a batch is messy**: how it looks, and how you talk with the assistants
  there (Michele, 2026-12-28). T08: an exacting author who comes back five times, goes into every
  conversation, edits by hand, and changes their mind.
- **Too many clicks**, above all in batches (Michele, 2026-12-28). T07. Agreed: one approval of the batch plan
  starts every build, and the end offers "Add all that passed".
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
