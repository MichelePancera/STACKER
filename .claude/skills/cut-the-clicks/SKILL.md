---
name: cut-the-clicks
description: Make a road through STACKER shorter and smoother - fewer clicks, waits, questions and things on screen for the same result. Use for a task that takes too many steps, such as batches, or feels slow or crowded.
---

Read `../improve-stacker/ground_rules.md`. Work on one road at a time, from the wish to the thing in the person's hands.

1. **Write the road down** by walking it: every click, choice, wait, and thing to read.
2. **Give each step one of these verdicts:**
   - *A decision only the person can make*: keep it, and show what they need to decide right there.
   - *The app knows the answer*: do it, show it, let them undo it.
   - *The same yes as before*: merge them into one.
   - *A look, not a decision*: show it where they already are.
   - *A wait*: show something useful now, finish in the background, and say when it is ready.
   - *Navigation*: bring the thing to them, or remove the page between.
3. **Imagine the shortest honest road**, as if the app didn't exist. Set the task's `par` in `evals/tasks/` from it.
   Raising a par to fit the app is cheating.
4. **Build it.** Undo is better than "Are you sure?". Keep asking only before what can't be taken back or what goes to other people.
   Remove what the new road replaces: two ways to do the same thing are one more thing to understand.
5. **On each screen left**: one main button, one place that says what is happening, words a teacher uses. Things for experts go one step away.
6. **Check that the same can be asked in the chat**, in one message.
7. Update the page's entry in `pages.json`, its `next/` states, its help page, its line in `control_hints.json`, and the Python tests.

Done when the walk shows fewer clicks, nobody lost a decision they wanted, and the numbers before and after are in the round's page.
