---
name: walk-the-app
description: Use STACKER as somebody who has never seen it, with a real objective, and record time, clicks, detours, confusion and annoyance. Use to test the app's experience, to check a UI change, or when asked whether something is intuitive.
---

Read `../improve-stacker/ground_rules.md` and `evals/README.md`.

There are two walks. Do yours first: it is cheap and tells you what to ask the testers.

## Your own walk

1. Start the test server on Haiku and open it in a browser at 1440 x 900 (Playwright; this is a look, not the browser tests, which run only when Michele asks):
   `python -m webapp.server.teamstand --team <new folder outside the repo> --people robin --user robin --port 8960 --ai haiku`.
   Build the pages first (`npm run build` in `webapp/web`) and check STACK answers.
2. Take a wish, not a feature. Decide what you would do **from the screenshot alone**, before reading any code.
3. At every screen write: what I want now, what I see first, what I clicked, what I expected, what happened.
   Count the clicks and the seconds until something useful showed.
4. React to what the app makes: disagree, change your mind, ask for something else, wander off and come back.
5. When unsure, ask the app's own assistant in plain words. Did it do it, or only explain it?
6. Look at each screenshot as a picture too: what draws the eye, how many buttons compete, what is said twice,
   what is cut or overlaps. In a chat: is it clear who is speaking, about which question, and whose turn it is?

## The blind testers

You know too much, so they are the measure:
`python tools/evals.py run <task> --out <new round folder>`, side by side with different `--port`s. Before three
runs of a task, call what you see a sign, not a result.

Then sort each finding by reproducing it yourself: a **real problem**, the **tester's own clumsiness**, or
**Haiku's answer** rather than the app's. Keep "I wanted X and there was no way" apart: those are wishes, not bugs.

Ask for impressions too (the report has them): would they use it, why, and what they would open next time, STACKER, Moodle's form or an AI chat.
"Maybe" with a reason is worth more than a yes. For what the eye takes in five seconds, `python tools/glance.py --out FOLDER moments.json`.

## Hand over

A short list, worst first. For each: the wish, the moment it went wrong (screenshot), what the person would have
expected, and the smallest change that would have helped. Say what went well, so nobody breaks it.
