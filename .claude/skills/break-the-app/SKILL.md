---
name: break-the-app
description: Try to crash STACKER or make it lose work, lie or get stuck - odd input, impatience, failures of the network, STACK or the AI, two windows, two people. Use before a release, after a change to conversations, builds, batches or saving, or when asked for reliability.
---

Read `../improve-stacker/ground_rules.md`. Work only on the test server (skill `walk-the-app` starts it) and in throwaway folders.

Read the change or area first and ask **what does this code take for granted?** Break that. Then the usual ways:

- **Impatience**: click twice, press Enter while it works, Stop in the middle, go back, reload, close the window during a build, come back tomorrow.
- **Odd input**: empty, enormous, another language, emoji, LaTeX and HTML in names, a name already taken, a file of the wrong kind, a scanned PDF, a broken XML.
- **The outside fails**: STACK down or slow, no internet, a wrong or empty key, the AI's answer cut short or nonsense, GitHub refusing, a full disk (simulate it, never fill the disk).
- **Two at once**: two windows on one question, two people on one draft, a batch and a hand edit, the bank changed underneath.
- **Odd wishes** to the assistant: something the app wasn't made for, a contradiction, "undo everything", a question about another question.
- **What is already watched** (a browser test: run it only when Michele asks): `python webapp/web/e2e/break_test.py` closes windows mid-word, presses twice, cuts the network and compares what the page says
  with the bank's git, in two or three minutes. Add there each new way you find.
- **What a hand edit touches**: `python tools/one_word_trip.py <folder of Moodle XML>` changes one word in every part of
  every question and lists what else moved. A minute or two for STACK's whole library; it must stay at the five it can't open.
- **Is it true?** When the app says saved, merged or passed, look in the bank's git. A false "done" is worse than a crash.

For each failure ask: did they lose work? were they told, in their words, what happened and what to do? could they go on?
A good failure answers no, yes, yes.

Most of this needs no AI: `webapp/server/standin.py` (with `--stack-down`) and the scripted sitting are free. Use Haiku for what only a real model shows.

Fix the cause with a regression test that fails without the fix. If one failure is an example of a kind (every
route that...), look for the rest of the kind before moving on. Report what you tried that held, too.
